// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QObject>
#include <QProcess>
#include <QJsonDocument>
#include <QJsonObject>
#include <QUrl>
#include <QTimer>
#include <QVariantMap>
#include "python_bin.h"

class LinuxTools : public QObject {
    Q_OBJECT
    Q_PROPERTY(QUrl helper MEMBER m_helper)
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(bool changing READ changing NOTIFY changed)
    Q_PROPERTY(QString error READ error NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
    Q_PROPERTY(QVariantMap data READ data NOTIFY changed)
public:
    explicit LinuxTools(QObject *parent = nullptr) : QObject(parent) {
        connect(&m_process, &QProcess::started, this, [this]{
            // QProcess buffers the request; closing the channel sends EOF after it drains.
            const qint64 expected = m_request.size();
            const qint64 accepted = m_process.write(m_request);
            m_request.clear();
            m_process.closeWriteChannel();
            if (accepted != expected) {
                m_error = QStringLiteral("Araç isteği yazılamadı.");
                m_process.kill();
            }
        });
        connect(&m_process, &QProcess::readyReadStandardOutput, this, [this]{ m_output += m_process.readAllStandardOutput(); });
        connect(&m_process, &QProcess::readyReadStandardError, this, [this]{ m_stderr = (m_stderr + m_process.readAllStandardError()).right(8000); });
        connect(&m_process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError code){
            if (code == QProcess::FailedToStart) {
                m_request.clear(); m_error = m_process.errorString();
                m_busy = false; m_changing = false; emit changed();
            } else if (code == QProcess::WriteError || code == QProcess::ReadError) {
                m_request.clear(); m_error = m_process.errorString(); m_process.kill();
            }
        });
        connect(&m_process, qOverload<int,QProcess::ExitStatus>(&QProcess::finished), this, [this](int code, QProcess::ExitStatus status){
            QJsonParseError parse;
            const auto document = QJsonDocument::fromJson(m_output, &parse);
            const auto result = document.object();
            const bool wasChanging = m_changing;
            m_busy = false; m_changing = false;
            if (!m_error.isEmpty()) { /* Preserve transport failures over response errors. */ }
            else if (parse.error != QJsonParseError::NoError || !document.isObject()) m_error = QStringLiteral("Araç yanıtı okunamadı. ") + QString::fromUtf8(m_stderr.right(500));
            else if (code != 0 || status != QProcess::NormalExit || result.contains("error")) m_error = result.value("error").toString(QStringLiteral("İşlem tamamlanamadı."));
            else if (result.contains("confirmation")) emit confirmationReady(result.value("confirmation").toObject().toVariantMap());
            else if (result.contains("items")) m_data = result.toVariantMap();
            else if (wasChanging) m_message = result.value("message").toString(QStringLiteral("Tamamlandı."));
            else m_data = result.toVariantMap();
            m_output.clear();
            m_output.squeeze();
            m_stderr.clear();
            m_stderr.squeeze();
            emit changed();
            if (wasChanging && m_error.isEmpty() && !result.contains("confirmation") && !result.contains("items")) QTimer::singleShot(0, this, [this]{ refresh(m_kind); });
        });
    }
    ~LinuxTools() override { if (m_process.state() != QProcess::NotRunning) { m_process.terminate(); m_process.waitForFinished(300); } }
    bool busy() const { return m_busy; }
    bool changing() const { return m_changing; }
    QString error() const { return m_error; }
    QString message() const { return m_message; }
    QVariantMap data() const { return m_data; }
    Q_INVOKABLE void refresh(const QString &kind) { start(kind, QStringLiteral("read"), kind == m_kind ? m_readId : QString()); }
    Q_INVOKABLE void query(const QString &kind, const QString &id) { start(kind, QStringLiteral("read"), id); }
    Q_INVOKABLE void act(const QString &kind, const QString &operation, const QString &id) { start(kind,operation,id); }
    Q_INVOKABLE void dismiss() { m_error.clear(); m_message.clear(); emit changed(); }
signals:
    void changed();
    void confirmationReady(const QVariantMap &item);
private:
    void start(const QString &kind, const QString &operation, const QString &id) {
        if (m_busy || !m_helper.isLocalFile()) return;
        if (kind != m_kind) m_readId.clear();
        if (operation == QStringLiteral("read")) m_readId=id;
        m_kind=kind; m_busy=true; m_changing=operation != QStringLiteral("read"); m_error.clear();
        m_output.clear(); m_stderr.clear();
        QJsonObject request{{"kind",kind},{"operation",operation},{"id",id}};
        m_request = QJsonDocument(request).toJson(QJsonDocument::Compact);
        // Limit encoded bytes, including JSON escaping, to the helper's stdin budget.
        if (m_request.size() > 8 * 1024 * 1024) {
            m_request.clear(); m_busy = false; m_changing = false;
            m_error = QStringLiteral("Araç isteği 8 MiB sınırını aşıyor.");
            emit changed(); return;
        }
        m_process.setProgram(resolveIslandPython());
        m_process.setArguments({QStringLiteral("-I"),m_helper.toLocalFile(),QStringLiteral("-")});
        emit changed(); m_process.start();
    }
    QUrl m_helper;
    QProcess m_process;
    QByteArray m_output,m_stderr,m_request;
    bool m_busy=false,m_changing=false;
    QString m_kind,m_readId,m_error,m_message;
    QVariantMap m_data;
};
