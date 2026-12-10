// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QDir>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QStandardPaths>
#include <QTimer>
#include <QUrl>
#include <utility>
#include "python_bin.h"

class WebPreviewBridge : public QObject {
    Q_OBJECT
    Q_PROPERTY(QUrl helper MEMBER m_helper)
    Q_PROPERTY(bool active READ active NOTIFY changed)
    Q_PROPERTY(bool loading READ loading NOTIFY changed)
    Q_PROPERTY(int progress READ progress NOTIFY changed)
    Q_PROPERTY(QString url READ url NOTIFY changed)
    Q_PROPERTY(QString title READ title NOTIFY changed)
    Q_PROPERTY(QString framePath READ framePath NOTIFY frameChanged)
    Q_PROPERTY(int frameSeq READ frameSeq NOTIFY frameChanged)
    Q_PROPERTY(bool canGoBack READ canGoBack NOTIFY changed)
    Q_PROPERTY(bool canGoForward READ canGoForward NOTIFY changed)
    Q_PROPERTY(bool muted READ muted NOTIFY changed)
    Q_PROPERTY(QString error READ error NOTIFY changed)
public:
    explicit WebPreviewBridge(QObject *parent = nullptr) : QObject(parent) {
        m_idleTimer.setSingleShot(true);
        m_idleTimer.setInterval(4000);
        connect(&m_idleTimer, &QTimer::timeout, this, [this] { shutdownHelper(); });

        connect(&m_process, &QProcess::started, this, [this] {
            if (!m_pendingCommands.isEmpty()) {
                for (const QByteArray &line : std::as_const(m_pendingCommands)) {
                    m_process.write(line);
                }
                m_pendingCommands.clear();
            }
        });
        connect(&m_process, &QProcess::readyReadStandardOutput, this, [this] {
            m_stdoutBuf += m_process.readAllStandardOutput();
            while (true) {
                const int nl = m_stdoutBuf.indexOf('\n');
                if (nl < 0) break;
                const QByteArray raw = m_stdoutBuf.left(nl).trimmed();
                m_stdoutBuf.remove(0, nl + 1);
                if (!raw.isEmpty()) handleEvent(raw);
            }
        });
        connect(&m_process, &QProcess::readyReadStandardError, this, [this] {
            m_stderrBuf = (m_stderrBuf + m_process.readAllStandardError()).right(4000);
        });
        connect(&m_process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError code) {
            if (code == QProcess::FailedToStart) {
                m_pendingCommands.clear();
                m_loading = false;
                m_error = QStringLiteral("Önizleme başlatılamadı: ") + m_process.errorString();
                emit changed();
            }
        });
        connect(&m_process, qOverload<int, QProcess::ExitStatus>(&QProcess::finished), this, [this](int code, QProcess::ExitStatus status) {
            m_stdoutBuf.clear();
            m_pendingCommands.clear();
            if (m_active && (code != 0 || status != QProcess::NormalExit)) {
                m_loading = false;
                if (m_error.isEmpty()) {
                    m_error = QStringLiteral("Sayfa önizleme işlemi sonlandı.");
                }
                emit changed();
            }
        });
    }

    ~WebPreviewBridge() override {
        m_idleTimer.stop();
        if (m_process.state() != QProcess::NotRunning) {
            m_process.write("{\"cmd\":\"quit\"}\n");
            m_process.closeWriteChannel();
            if (!m_process.waitForFinished(300)) {
                m_process.terminate();
                if (!m_process.waitForFinished(300)) m_process.kill();
            }
        }
    }

    bool active() const { return m_active; }
    bool loading() const { return m_loading; }
    int progress() const { return m_progress; }
    QString url() const { return m_url; }
    QString title() const { return m_title; }
    QString framePath() const { return m_framePath; }
    int frameSeq() const { return m_frameSeq; }
    bool canGoBack() const { return m_canGoBack; }
    bool canGoForward() const { return m_canGoForward; }
    bool muted() const { return m_muted; }
    QString error() const { return m_error; }

    Q_INVOKABLE void openUrl(const QString &targetUrl, int width = 456, int height = 384) {
        const QString clean = targetUrl.trimmed();
        const QUrl parsed(clean);
        const QString scheme = parsed.scheme().toLower();
        if ((scheme != QStringLiteral("http") && scheme != QStringLiteral("https")) || !parsed.isValid() || parsed.host().isEmpty()) {
            m_error = QStringLiteral("Geçersiz bağlantı adresi.");
            m_loading = false;
            emit changed();
            return;
        }
        m_idleTimer.stop();
        m_active = true;
        m_loading = true;
        m_progress = 5;
        m_url = clean;
        m_title = parsed.host();
        m_error.clear();
        m_framePath.clear();
        m_frameSeq = 0;
        m_canGoBack = false;
        m_canGoForward = false;
        emit frameChanged();
        emit changed();

        sendCommand(QJsonObject{
            {QStringLiteral("cmd"), QStringLiteral("open")},
            {QStringLiteral("url"), clean},
            {QStringLiteral("width"), qBound(240, width, 900)},
            {QStringLiteral("height"), qBound(180, height, 900)},
        });
    }

    Q_INVOKABLE void clickAt(qreal x, qreal y) {
        if (!m_active) return;
        sendCommand(QJsonObject{
            {QStringLiteral("cmd"), QStringLiteral("click")},
            {QStringLiteral("x"), x},
            {QStringLiteral("y"), y},
        });
    }

    Q_INVOKABLE void scrollAt(qreal dx, qreal dy, qreal x, qreal y) {
        if (!m_active) return;
        sendCommand(QJsonObject{
            {QStringLiteral("cmd"), QStringLiteral("scroll")},
            {QStringLiteral("dx"), dx},
            {QStringLiteral("dy"), dy},
            {QStringLiteral("x"), x},
            {QStringLiteral("y"), y},
        });
    }

    Q_INVOKABLE void goBack() {
        if (!m_active) return;
        sendCommand(QJsonObject{{QStringLiteral("cmd"), QStringLiteral("back")}});
    }

    Q_INVOKABLE void goForward() {
        if (!m_active) return;
        sendCommand(QJsonObject{{QStringLiteral("cmd"), QStringLiteral("forward")}});
    }

    Q_INVOKABLE void reload() {
        if (!m_active || m_url.isEmpty()) return;
        m_error.clear();
        m_loading = true;
        m_progress = 10;
        emit changed();
        sendCommand(QJsonObject{{QStringLiteral("cmd"), QStringLiteral("reload")}});
    }

    Q_INVOKABLE void setMuted(bool mute) {
        if (m_muted == mute) return;
        m_muted = mute;
        emit changed();
        if (m_process.state() == QProcess::Running) {
            sendCommand(QJsonObject{
                {QStringLiteral("cmd"), QStringLiteral("mute")},
                {QStringLiteral("muted"), mute},
            });
        }
    }

    Q_INVOKABLE void resizeViewport(int width, int height) {
        if (!m_active || m_process.state() != QProcess::Running) return;
        sendCommand(QJsonObject{
            {QStringLiteral("cmd"), QStringLiteral("resize")},
            {QStringLiteral("width"), qBound(240, width, 900)},
            {QStringLiteral("height"), qBound(180, height, 900)},
        });
    }

    Q_INVOKABLE void stopPreview() {
        if (m_active) {
            m_active = false;
            m_loading = false;
            m_framePath.clear();
            m_frameSeq = 0;
            m_error.clear();
            emit frameChanged();
            emit changed();
        }
        if (m_process.state() == QProcess::Running) {
            m_process.write("{\"cmd\":\"stop\"}\n");
            m_idleTimer.start();
        }
    }

signals:
    void changed();
    void frameChanged();

private:
    bool isTrustedFrameUri(const QString &uri, QString *cleanUriOut) const {
        const QUrl parsed(uri);
        if (!parsed.isLocalFile()) return false;
        const QString runtime = QStandardPaths::writableLocation(QStandardPaths::RuntimeLocation);
        if (runtime.isEmpty()) return false;
        const QString expectedDir = QDir(runtime).filePath(QStringLiteral("efon-island-web-preview"));
        const QString local = parsed.toLocalFile();
        const QFileInfo info(local);
        if (!info.isFile() || info.isSymLink()) return false;
        const QString canonicalDir = QFileInfo(expectedDir).canonicalFilePath();
        const QString canonicalFile = info.canonicalFilePath();
        if (canonicalDir.isEmpty() || !canonicalFile.startsWith(canonicalDir + QLatin1Char('/'))) return false;
        if (cleanUriOut) *cleanUriOut = QUrl::fromLocalFile(canonicalFile).toString();
        return true;
    }

    void handleEvent(const QByteArray &raw) {
        QJsonParseError err;
        const auto doc = QJsonDocument::fromJson(raw, &err);
        if (err.error != QJsonParseError::NoError || !doc.isObject()) return;
        const auto obj = doc.object();
        const QString ev = obj.value(QStringLiteral("event")).toString();
        if (ev == QStringLiteral("ready")) return;
        if (!m_active && ev != QStringLiteral("state")) return;

        bool metaChanged = false;
        bool hasFrame = false;

        if (obj.contains(QStringLiteral("loading"))) {
            const bool nextLoading = obj.value(QStringLiteral("loading")).toBool();
            if (m_loading != nextLoading) { m_loading = nextLoading; metaChanged = true; }
        }
        if (obj.contains(QStringLiteral("progress"))) {
            const int nextProg = obj.value(QStringLiteral("progress")).toInt();
            if (m_progress != nextProg) { m_progress = nextProg; metaChanged = true; }
        }
        if (obj.contains(QStringLiteral("url"))) {
            const QString nextUrl = obj.value(QStringLiteral("url")).toString();
            if (!nextUrl.isEmpty() && m_url != nextUrl) { m_url = nextUrl; metaChanged = true; }
        }
        if (obj.contains(QStringLiteral("title"))) {
            const QString nextTitle = obj.value(QStringLiteral("title")).toString();
            if (m_title != nextTitle) { m_title = nextTitle; metaChanged = true; }
        }
        if (obj.contains(QStringLiteral("canGoBack"))) {
            const bool nextBack = obj.value(QStringLiteral("canGoBack")).toBool();
            if (m_canGoBack != nextBack) { m_canGoBack = nextBack; metaChanged = true; }
        }
        if (obj.contains(QStringLiteral("canGoForward"))) {
            const bool nextFwd = obj.value(QStringLiteral("canGoForward")).toBool();
            if (m_canGoForward != nextFwd) { m_canGoForward = nextFwd; metaChanged = true; }
        }
        if (obj.contains(QStringLiteral("muted"))) {
            const bool nextMuted = obj.value(QStringLiteral("muted")).toBool();
            if (m_muted != nextMuted) { m_muted = nextMuted; metaChanged = true; }
        }
        if (obj.contains(QStringLiteral("error"))) {
            const QString nextErr = obj.value(QStringLiteral("error")).toString();
            if (m_error != nextErr) { m_error = nextErr; metaChanged = true; }
        }

        if (ev == QStringLiteral("frame") && m_active) {
            const int seq = obj.value(QStringLiteral("seq")).toInt();
            QString cleanUri;
            if (isTrustedFrameUri(obj.value(QStringLiteral("path")).toString(), &cleanUri) && seq >= m_frameSeq) {
                m_frameSeq = seq;
                m_framePath = cleanUri;
                hasFrame = true;
            }
        }
        if (metaChanged) emit changed();
        if (hasFrame) emit frameChanged();
    }

    void sendCommand(const QJsonObject &cmd) {
        if (!m_helper.isLocalFile()) {
            m_error = QStringLiteral("Önizleme yardımcısı bulunamadı.");
            m_loading = false;
            emit changed();
            return;
        }
        const QByteArray payload = QJsonDocument(cmd).toJson(QJsonDocument::Compact) + '\n';
        if (m_process.state() == QProcess::Running) {
            m_process.write(payload);
            return;
        }
        m_pendingCommands.append(payload);
        if (m_process.state() == QProcess::Starting) return;
        m_stdoutBuf.clear();
        m_stderrBuf.clear();
        m_process.setProgram(resolveIslandPython());
        m_process.setArguments({QStringLiteral("-I"), m_helper.toLocalFile()});
        m_process.start();
    }

    void shutdownHelper() {
        if (m_active || m_process.state() == QProcess::NotRunning) return;
        m_process.write("{\"cmd\":\"quit\"}\n");
        m_process.closeWriteChannel();
        QTimer::singleShot(300, this, [this] {
            if (!m_active && m_process.state() != QProcess::NotRunning) {
                m_process.terminate();
            }
        });
    }

    QUrl m_helper;
    QProcess m_process;
    QTimer m_idleTimer;
    QByteArray m_stdoutBuf;
    QByteArray m_stderrBuf;
    QList<QByteArray> m_pendingCommands;
    bool m_active = false;
    bool m_loading = false;
    int m_progress = 0;
    QString m_url;
    QString m_title;
    QString m_framePath;
    int m_frameSeq = 0;
    bool m_canGoBack = false;
    bool m_canGoForward = false;
    bool m_muted = true;
    QString m_error;
};
