// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QAbstractItemModel>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QImage>
#include <QBuffer>
#include <QJsonDocument>
#include <QJsonArray>
#include <QSaveFile>
#include <QStandardPaths>
#include <QUrl>
#include <QUuid>
#include <QSet>
#include <QFileInfo>
#include <cmath>
#include <algorithm>

class IslandData : public QObject {
    Q_OBJECT
    Q_PROPERTY(QAbstractItemModel* sourceModel READ sourceModel WRITE setSourceModel NOTIFY sourceModelChanged)
    Q_PROPERTY(QVariantList entries READ entries NOTIFY entriesChanged)
    Q_PROPERTY(int unreadCount READ unreadCount NOTIFY entriesChanged)
    Q_PROPERTY(QVariantMap calendar READ calendar NOTIFY calendarChanged)
public:
    explicit IslandData(QObject* parent=nullptr): QObject(parent) {
        m_path=QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation)+"/efon-island";
        QDir().mkpath(m_path);
        QFile::setPermissions(m_path,QFile::ReadOwner|QFile::WriteOwner|QFile::ExeOwner);
        QFile file(m_path+"/notifications.json");
        if(file.open(QIODevice::ReadOnly) && file.size()<8*1024*1024) {
            const auto document=QJsonDocument::fromJson(file.readAll());
            const auto values=document.isArray()?document.array().toVariantList():document.object().value("entries").toArray().toVariantList();
            for(const auto& key:document.object().value("ignored").toArray())m_ignored.insert(key.toString());
            bool sanitized=false;
            for(const auto& v:values.mid(0,100)) {
                auto row=v.toMap(); row["live"]=false;
                if(row.contains("pictureWidth") && row.contains("pictureHeight")) {
                    const bool fixed = isMediaAttachment(
                        row.value("pictureWidth").toInt(),
                        row.value("pictureHeight").toInt(),
                        row.value("hasMediaUrl").toBool()
                    );
                    if(row.value("hasMediaPreview").toBool() != fixed) {
                        row["hasMediaPreview"] = fixed;
                        sanitized = true;
                    }
                }
                if(!systemFeedback(row))m_entries.append(row);
            }
            if(sanitized)save();
        }
        refreshCalendar();
        auto* timer=new QTimer(this); timer->setInterval(60000);
        connect(timer,&QTimer::timeout,this,&IslandData::refreshCalendar); timer->start();
    }
    QAbstractItemModel* sourceModel()const{return m_model;}
    QVariantList entries()const{return m_entries;}
    int unreadCount()const{int count=0;for(const auto& v:m_entries)if(!v.toMap().value("read").toBool())++count;return count;}
    QVariantMap calendar()const{return m_calendar;}
    void setSourceModel(QAbstractItemModel* model){
        if(m_model==model)return;
        if(m_model)disconnect(m_model,nullptr,this,nullptr);
        m_model=model;
        if(model){
            connect(model,&QAbstractItemModel::rowsInserted,this,[this](const QModelIndex&,int,int){capture();});
            connect(model,&QAbstractItemModel::dataChanged,this,[this]{capture();});
            connect(model,&QAbstractItemModel::modelReset,this,[this]{capture();});
            capture();
        }
        emit sourceModelChanged();
    }
    Q_INVOKABLE void markRead(){for(auto& v:m_entries){auto r=v.toMap();r["read"]=true;v=r;}save();}
    Q_INVOKABLE void clear(){for(const auto& v:m_entries)m_ignored.insert(v.toMap().value("key").toString());m_entries.clear();save();}
    Q_INVOKABLE void forget(int row){if(row<0||row>=m_entries.size())return;m_ignored.insert(m_entries.at(row).toMap().value("key").toString());m_entries.removeAt(row);save();}
    Q_INVOKABLE int liveRow(int archiveRow)const{
        if(!m_model||archiveRow<0||archiveRow>=m_entries.size())return -1;
        auto entry=m_entries.at(archiveRow).toMap();
        if(!entry.value("live").toBool())return -1;
        int role=roleFor("notificationId");
        for(int i=0;i<m_model->rowCount();++i)if(m_model->data(m_model->index(i,0),role).toString()==entry.value("id").toString())return i;
        return -1;
    }
    Q_INVOKABLE bool setEntryMediaPreview(const QString& id, double createdMs, const QString& pictureUri) {
        if (id.isEmpty() || pictureUri.isEmpty()) return false;
        const QUrl parsed(pictureUri);
        if (!parsed.isLocalFile()) return false;
        const QString runtime = QStandardPaths::writableLocation(QStandardPaths::RuntimeLocation);
        if (runtime.isEmpty()) return false;
        const QString expectedDir = QDir(runtime).filePath(QStringLiteral("efon-island-wa-media"));
        const QFileInfo info(parsed.toLocalFile());
        if (!info.isFile() || info.isSymLink()) return false;
        const QString canDir = QFileInfo(expectedDir).canonicalFilePath();
        const QString canFile = info.canonicalFilePath();
        if (canDir.isEmpty() || !canFile.startsWith(canDir + QLatin1Char('/'))) return false;
        const QImage img(canFile);
        if (img.isNull() || img.width() <= 0 || img.height() <= 0) return false;
        const QString safeUri = QUrl::fromLocalFile(canFile).toString();
        bool updated = false;
        QString preservedAvatar;
        for (int i = 0; i < m_entries.size(); ++i) {
            auto row = m_entries.at(i).toMap();
            if (row.value("id").toString() != id) continue;
            const QString createdStr = row.value("created").toString();
            const QDateTime dt = QDateTime::fromString(createdStr, Qt::ISODateWithMs).isValid()
                ? QDateTime::fromString(createdStr, Qt::ISODateWithMs)
                : QDateTime::fromString(createdStr, Qt::ISODate);
            if (createdMs > 0 && dt.isValid() && std::abs(double(dt.toMSecsSinceEpoch()) - createdMs) > 5000.0) continue;
            const QString existingAvatar = row.value("avatar").toString();
            const QString existingPic = row.value("picture").toString();
            if (existingAvatar.isEmpty() && !existingPic.isEmpty() && existingPic != safeUri) {
                row["avatar"] = existingPic;
            }
            if (preservedAvatar.isEmpty()) preservedAvatar = row.value("avatar").toString();
            row["picture"] = safeUri;
            row["pictureWidth"] = img.width();
            row["pictureHeight"] = img.height();
            row["hasMediaUrl"] = true;
            row["hasMediaPreview"] = true;
            m_entries[i] = row;
            updated = true;
        }
        if (m_mediaOverrides.size() >= 100) m_mediaOverrides.clear();
        QVariantMap ovMap{
            {QStringLiteral("createdMs"), createdMs},
            {QStringLiteral("picture"), safeUri},
            {QStringLiteral("pictureWidth"), img.width()},
            {QStringLiteral("pictureHeight"), img.height()},
        };
        if (!preservedAvatar.isEmpty()) ovMap.insert(QStringLiteral("avatar"), preservedAvatar);
        m_mediaOverrides.insert(id, ovMap);
        if (updated) save();
        else emit entriesChanged();
        return true;
    }
    // Fixed-path, bounded reader for the local audio collector; no arbitrary file access from QML.
    Q_INVOKABLE QVariantMap audioPeaks() const {
        const QString runtime = QStandardPaths::writableLocation(QStandardPaths::RuntimeLocation);
        if (runtime.isEmpty()) return {};
        const QString path = runtime + QStringLiteral("/efon-island-audio-peaks.json");
        const QFileInfo info(path);
        if (!info.isFile() || info.isSymLink() || info.size() > 4096) return {};
        QFile file(path);
        if (!file.open(QIODevice::ReadOnly)) return {};
        const auto doc = QJsonDocument::fromJson(file.read(4097));
        if (!doc.isObject()) return {};
        const auto object = doc.object();
        const double stamp = object.value("ts").toDouble(-1);
        const double age = QDateTime::currentMSecsSinceEpoch() / 1000.0 - stamp;
        if (!std::isfinite(stamp) || age < -1 || age > 1.5) return {};
        auto parseBars = [](const QJsonValue &val, int expectedSize = 4) -> QVariantList {
            const auto arr = val.toArray();
            if (arr.size() != expectedSize) return {};
            QVariantList out;
            out.reserve(expectedSize);
            for (const auto &item : arr) {
                if (!item.isDouble() || !std::isfinite(item.toDouble())) return {};
                out.append(std::clamp(item.toDouble(), 0.0, 1.0));
            }
            return out;
        };
        const QVariantList values = parseBars(object.value("bars"), 4);
        if (values.size() != 4) return {};
        const QVariantList zeros{0.0, 0.0, 0.0, 0.0};
        const QVariantList values6 = parseBars(object.value("bars6"), 6);
        const QVariantList selfValues = parseBars(object.value("selfBars"), 4);
        const QVariantList peerValues = parseBars(object.value("peerBars"), 4);
        QVariantList peerWeights;
        const auto wArr = object.value("peerWeights").toArray();
        peerWeights.reserve(wArr.size());
        for (const auto &item : wArr) {
            if (item.isDouble() && std::isfinite(item.toDouble()))
                peerWeights.append(std::clamp(item.toDouble(), 0.0, 1.0));
        }
        return {
            {"bars", values},
            {"bars6", values6},
            {"selfBars", selfValues.size() == 4 ? selfValues : zeros},
            {"peerBars", peerValues.size() == 4 ? peerValues : zeros},
            {"peerWeights", peerWeights},
        };
    }
    Q_INVOKABLE void refreshCalendar(){
        QFile file(m_path+"/calendar.json");
        if(!file.open(QIODevice::ReadOnly)||file.size()>4*1024*1024)return;
        const auto next=QJsonDocument::fromJson(file.readAll()).object().toVariantMap();
        if(next!=m_calendar){m_calendar=next;emit calendarChanged();}
    }
signals:
    void sourceModelChanged();void entriesChanged();void calendarChanged();
private:
    static bool systemFeedback(const QVariantMap& row) {
        const auto app=row.value("applicationName").toString();
        const auto summary=row.value("summary").toString();
        const bool source=app=="notify-send"||app=="Sistem"||app=="ASUS ROG";
        return source && (summary=="Caps Lock"||summary=="Num Lock"||summary.startsWith("Fan Profili:")||summary=="Aura Klavye Işığı");
    }
    int roleFor(const QByteArray& name)const {if(!m_model)return -1;const auto roles=m_model->roleNames();for(auto i=roles.begin();i!=roles.end();++i)if(i.value()==name)return i.key();return -1;}
    QVariant data(int row,const QByteArray& role)const{const int r=roleFor(role);if(r<0)return {};return m_model->data(m_model->index(row,0),r);}
    static bool isImageExt(const QString& path) {
        const QString low = path.toLower();
        return low.endsWith(".png") || low.endsWith(".jpg") || low.endsWith(".jpeg") || low.endsWith(".webp") || low.endsWith(".gif");
    }
    static QString localFileIfImage(const QString& s) {
        if (s.isEmpty()) return {};
        const QUrl u = QUrl::fromUserInput(s);
        const QString local = u.isLocalFile() ? u.toLocalFile() : (s.startsWith('/') ? s : QString{});
        if (local.isEmpty() || !isImageExt(local)) return {};
        const QFileInfo fi(local);
        if (!fi.isFile() || fi.isSymLink() || fi.size() <= 0 || fi.size() > 16 * 1024 * 1024) return {};
        return local;
    }
    static QString extractUrlMediaPath(const QVariant& urlsVar) {
        if (urlsVar.canConvert<QList<QUrl>>()) {
            const auto list = urlsVar.value<QList<QUrl>>();
            for (const QUrl& u : list) {
                const QString ok = localFileIfImage(u.toString());
                if (!ok.isEmpty()) return ok;
            }
        }
        const QVariantList vlist = urlsVar.toList();
        for (const QVariant& v : vlist) {
            const QString ok = localFileIfImage(v.toUrl().isValid() ? v.toUrl().toString() : v.toString());
            if (!ok.isEmpty()) return ok;
        }
        return {};
    }
    static QString extractHintMediaPath(const QVariantMap& hints) {
        return localFileIfImage(hints.value("image-path").toString());
    }
    // Avatars/channel icons arrive as <=192x192 squares (even via image-path); only flag real shared photos/screenshots.
    static bool isMediaAttachment(int origW, int origH, bool fromExplicitUrl) {
        if (origW <= 0 || origH <= 0) return false;
        if (fromExplicitUrl && (origW >= 64 || origH >= 64)) return true;
        const bool nonSquare = (std::abs(origW - origH) > 12) && (std::max(origW, origH) >= 120);
        const bool largePhoto = (origW >= 220 && origH >= 220);
        return largePhoto || nonSquare;
    }
    void capture(){
        if(!m_model)return;
        bool changed=false;
        for(int i=0;i<m_model->rowCount();++i){
            const QString id=data(i,"notificationId").toString();
            const QString summary=data(i,"summary").toString().left(1024);
            if(id.isEmpty()||summary.isEmpty())continue;
            if(systemFeedback(QVariantMap{{"applicationName",data(i,"applicationName")},{"summary",summary}}))continue;
            const auto created=data(i,"created").toDateTime();
            const QString key=id+":"+created.toString(Qt::ISODateWithMs);
            if(m_ignored.contains(key))continue;
            int found=-1;
            for(int j=0;j<m_entries.size();++j)if(m_entries.at(j).toMap().value("key").toString()==key){found=j;break;}
            QVariantMap row=found<0?QVariantMap{}:m_entries.at(found).toMap();
            row["id"]=id;row["key"]=key;row["live"]=true;
            row["summary"]=summary;row["body"]=data(i,"body").toString().left(8192);
            row["applicationName"]=data(i,"applicationName").toString();row["applicationIconName"]=data(i,"applicationIconName").toString();
            row["originName"]=data(i,"originName").toString();
            row["created"]=created.isValid()?created.toString(Qt::ISODateWithMs):QDateTime::currentDateTime().toString(Qt::ISODateWithMs);
            row["hasDefaultAction"]=data(i,"hasDefaultAction").toBool();
            row["actionNames"]=data(i,"actionNames");row["actionLabels"]=data(i,"actionLabels");
            QImage image=qvariant_cast<QImage>(data(i,"image"));
            const QString urlMediaPath = extractUrlMediaPath(data(i,"urls"));
            const QString hintMediaPath = urlMediaPath.isEmpty() ? extractHintMediaPath(data(i,"hints").toMap()) : QString{};
            const QString mediaPath = !urlMediaPath.isEmpty() ? urlMediaPath : hintMediaPath;
            bool loadedFromUrl = false;
            if (!mediaPath.isEmpty()) {
                QImage fileImg(mediaPath);
                if (!fileImg.isNull() && (image.isNull() || (image.width() <= 96 && image.height() <= 96))) {
                    if (!image.isNull() && row.value("avatar").toString().isEmpty()) {
                        QImage av = image.width() > 128 || image.height() > 128
                            ? image.scaled(128, 128, Qt::KeepAspectRatio, Qt::SmoothTransformation)
                            : image;
                        QByteArray avBytes;
                        QBuffer avBuf(&avBytes);
                        avBuf.open(QIODevice::WriteOnly);
                        av.save(&avBuf, "PNG");
                        row["avatar"] = QStringLiteral("data:image/png;base64,") + QString::fromLatin1(avBytes.toBase64());
                    }
                    image = fileImg;
                    loadedFromUrl = !urlMediaPath.isEmpty();
                }
            }
            if(!image.isNull()){
                const int origW = image.width();
                const int origH = image.height();
                if (origW > 520 || origH > 520) {
                    image = image.scaled(520, 520, Qt::KeepAspectRatio, Qt::SmoothTransformation);
                }
                const bool useJpeg = !image.hasAlphaChannel() && (origW > 96 || origH > 96);
                QByteArray bytes;QBuffer buffer(&bytes);buffer.open(QIODevice::WriteOnly);
                image.save(&buffer, useJpeg ? "JPEG" : "PNG", useJpeg ? 86 : -1);
                const QString mime = useJpeg ? QStringLiteral("jpeg") : QStringLiteral("png");
                row["picture"]="data:image/"+mime+";base64,"+QString::fromLatin1(bytes.toBase64());
                row["pictureWidth"]=origW;
                row["pictureHeight"]=origH;
                row["hasMediaUrl"]=loadedFromUrl;
                row["hasMediaPreview"]=isMediaAttachment(origW, origH, loadedFromUrl);
            }
            if(const auto ovIt = m_mediaOverrides.constFind(row.value("id").toString()); ovIt != m_mediaOverrides.constEnd()){
                const QString createdStr = row.value("created").toString();
                const QDateTime dt = QDateTime::fromString(createdStr, Qt::ISODateWithMs).isValid()
                    ? QDateTime::fromString(createdStr, Qt::ISODateWithMs)
                    : QDateTime::fromString(createdStr, Qt::ISODate);
                const double overMs = ovIt->value("createdMs").toDouble();
                if(overMs <= 0 || !dt.isValid() || std::abs(double(dt.toMSecsSinceEpoch()) - overMs) <= 5000.0){
                    const QString curPic = row.value("picture").toString();
                    const QString ovPic = ovIt->value("picture").toString();
                    const QString ovAvatar = ovIt->value("avatar").toString();
                    if(row.value("avatar").toString().isEmpty()){
                        if(!curPic.isEmpty() && curPic != ovPic) row["avatar"] = curPic;
                        else if(!ovAvatar.isEmpty()) row["avatar"] = ovAvatar;
                    }
                    row["picture"] = ovIt->value("picture");
                    row["pictureWidth"] = ovIt->value("pictureWidth");
                    row["pictureHeight"] = ovIt->value("pictureHeight");
                    row["hasMediaUrl"] = true;
                    row["hasMediaPreview"] = true;
                }
            }
            if(found<0){row["read"]=false;m_entries.prepend(row);changed=true;}
            else if(m_entries.at(found).toMap()!=row){m_entries[found]=row;changed=true;}
        }
        while(m_entries.size()>100)m_entries.removeLast();
        if(changed)save();
    }
    void save(){
        QSaveFile file(m_path+"/notifications.json");
        if(file.open(QIODevice::WriteOnly)){
            file.setPermissions(QFile::ReadOwner|QFile::WriteOwner);
            QJsonArray ignored; for(const auto& key:m_ignored)ignored.append(key);
            file.write(QJsonDocument(QJsonObject{{"entries",QJsonArray::fromVariantList(m_entries)},{"ignored",ignored}}).toJson(QJsonDocument::Compact));file.commit();
        }
        emit entriesChanged();
    }
    QPointer<QAbstractItemModel> m_model;QString m_path;QVariantList m_entries;QVariantMap m_calendar;QSet<QString> m_ignored;QHash<QString,QVariantMap> m_mediaOverrides;
};
