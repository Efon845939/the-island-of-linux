// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QDir>
#include <QFileInfo>
#include <QObject>
#include <QSocketNotifier>
#include <QStandardPaths>
#include <QTimer>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>

class IslandTerminal : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool running READ running NOTIFY stateChanged)
    Q_PROPERTY(QString outputText READ outputText NOTIFY outputChanged)
    Q_PROPERTY(QString cwd READ cwd NOTIFY stateChanged)
    Q_PROPERTY(int exitCode READ exitCode NOTIFY stateChanged)
public:
    explicit IslandTerminal(QObject *parent = nullptr) : QObject(parent) {
        m_reapTimer.setInterval(250);
        connect(&m_reapTimer, &QTimer::timeout, this, &IslandTerminal::pollChild);
    }

    ~IslandTerminal() override {
        stop();
    }

    bool running() const { return m_childPid > 0 && m_masterFd >= 0; }
    QString outputText() const { return m_output; }
    QString cwd() const { return m_cwd; }
    int exitCode() const { return m_exitCode; }

    Q_INVOKABLE void start(const QString &cwd = QString()) {
        stop();
        const QString homeDir = QStandardPaths::writableLocation(QStandardPaths::HomeLocation);
        QString startDir = homeDir.isEmpty() ? QDir::homePath() : homeDir;
        if (!cwd.trimmed().isEmpty()) {
            const QFileInfo fi(cwd.trimmed());
            if (fi.exists() && fi.isDir()) startDir = fi.canonicalFilePath();
        }
        m_cwd = startDir;
        m_output.clear();
        m_escState = Normal;
        m_exitCode = 0;

        const int master = ::posix_openpt(O_RDWR | O_NOCTTY);
        if (master < 0) {
            appendPlain(QStringLiteral("[Terminal açılamadı: PTY oluşturulamadı]\n"));
            emit stateChanged();
            return;
        }
        if (::grantpt(master) != 0 || ::unlockpt(master) != 0) {
            ::close(master);
            appendPlain(QStringLiteral("[Terminal açılamadı: PTY izni alınamadı]\n"));
            emit stateChanged();
            return;
        }
        char slaveBuf[256] = {};
        if (::ptsname_r(master, slaveBuf, sizeof(slaveBuf)) != 0) {
            ::close(master);
            appendPlain(QStringLiteral("[Terminal açılamadı: PTY adı alınamadı]\n"));
            emit stateChanged();
            return;
        }
        ::fcntl(master, F_SETFD, FD_CLOEXEC);

        const pid_t pid = ::fork();
        if (pid < 0) {
            ::close(master);
            appendPlain(QStringLiteral("[Terminal açılamadı: süreç başlatılamadı]\n"));
            emit stateChanged();
            return;
        }

        if (pid == 0) {
            ::close(master);
            ::setsid();
            const int slave = ::open(slaveBuf, O_RDWR);
            if (slave < 0) _exit(127);
            ::ioctl(slave, TIOCSCTTY, 0);

            struct winsize ws {};
            ws.ws_col = 72;
            ws.ws_row = 24;
            ::ioctl(slave, TIOCSWINSZ, &ws);

            struct termios tio {};
            if (::tcgetattr(slave, &tio) == 0) {
                tio.c_lflag &= ~ECHO;
                ::tcsetattr(slave, TCSANOW, &tio);
            }

            ::dup2(slave, STDIN_FILENO);
            ::dup2(slave, STDOUT_FILENO);
            ::dup2(slave, STDERR_FILENO);
            if (slave > STDERR_FILENO) ::close(slave);

            const QByteArray dirBytes = startDir.toUtf8();
            if (!dirBytes.isEmpty()) {
                if (::chdir(dirBytes.constData()) != 0) { /* keep inherited cwd on failure */ }
            }

            ::setenv("TERM", "xterm-256color", 1);
            ::setenv("PAGER", "cat", 1);
            ::setenv("GIT_PAGER", "cat", 1);
            ::setenv("PS1", "\\W $ ", 1);

            const char *shell = ::access("/usr/bin/bash", X_OK) == 0 ? "/usr/bin/bash"
                : ::access("/bin/bash", X_OK) == 0 ? "/bin/bash" : "/bin/sh";
            char *argv_bash[] = { const_cast<char *>(shell), const_cast<char *>("-i"), nullptr };
            ::execv(shell, argv_bash);
            _exit(127);
        }

        const int flags = ::fcntl(master, F_GETFL, 0);
        if (flags >= 0) ::fcntl(master, F_SETFL, flags | O_NONBLOCK);
        m_masterFd = master;
        m_childPid = pid;
        m_notifier = new QSocketNotifier(m_masterFd, QSocketNotifier::Read, this);
        connect(m_notifier, &QSocketNotifier::activated, this, &IslandTerminal::onReadyRead);
        m_reapTimer.start();
        emit outputChanged();
        emit stateChanged();
    }

    Q_INVOKABLE void stop() {
        m_reapTimer.stop();
        if (m_notifier) {
            m_notifier->setEnabled(false);
            m_notifier->deleteLater();
            m_notifier = nullptr;
        }
        if (m_masterFd >= 0) {
            ::close(m_masterFd);
            m_masterFd = -1;
        }
        if (m_childPid > 0) {
            ::kill(m_childPid, SIGHUP);
            int status = 0;
            if (::waitpid(m_childPid, &status, WNOHANG) == 0) {
                ::kill(m_childPid, SIGTERM);
                ::usleep(10000);
                if (::waitpid(m_childPid, &status, WNOHANG) == 0) {
                    ::kill(m_childPid, SIGKILL);
                    ::waitpid(m_childPid, &status, WNOHANG);
                }
            }
            m_childPid = -1;
        }
        m_output.clear();
        m_output.squeeze();
        m_escState = Normal;
        emit outputChanged();
        emit stateChanged();
    }

    Q_INVOKABLE void sendCommand(const QString &cmd) {
        if (!running()) return;
        const QString clean = cmd;
        if (!clean.isEmpty()) {
            appendPlain(clean + QLatin1Char('\n'));
        } else {
            appendPlain(QStringLiteral("\n"));
        }
        const QByteArray bytes = clean.toUtf8() + '\n';
        writeAll(bytes);
    }

    Q_INVOKABLE void sendInterrupt() {
        if (!running()) return;
        const char ctrlC = '\x03';
        ::write(m_masterFd, &ctrlC, 1);
        const pid_t fg = ::tcgetpgrp(m_masterFd);
        if (fg > 0) ::kill(-fg, SIGINT);
        appendPlain(QStringLiteral("^C\n"));
    }

    Q_INVOKABLE void clear() {
        m_output.clear();
        m_output.squeeze();
        emit outputChanged();
    }

signals:
    void stateChanged();
    void outputChanged();

private:
    enum EscState { Normal, EscStart, CsiSeq, OscSeq, OscEsc };

    void writeAll(const QByteArray &bytes) {
        if (m_masterFd < 0) return;
        const char *ptr = bytes.constData();
        qint64 left = bytes.size();
        while (left > 0) {
            const ssize_t w = ::write(m_masterFd, ptr, static_cast<size_t>(left));
            if (w > 0) {
                ptr += w;
                left -= w;
            } else if (errno == EAGAIN || errno == EINTR) {
                continue;
            } else {
                break;
            }
        }
    }

    void appendPlain(const QString &text) {
        if (text.isEmpty()) return;
        m_output += text;
        trimBuffer();
        emit outputChanged();
    }

    void trimBuffer() {
        constexpr int kMaxChars = 28000;
        constexpr int kMaxLines = 280;
        if (m_output.size() > kMaxChars) {
            m_output.remove(0, m_output.size() - kMaxChars);
            const int nl = m_output.indexOf(QLatin1Char('\n'));
            if (nl >= 0 && nl < 400) m_output.remove(0, nl + 1);
        }
        int lines = 0;
        for (int i = m_output.size() - 1; i >= 0; --i) {
            if (m_output.at(i) == QLatin1Char('\n')) {
                ++lines;
                if (lines > kMaxLines) {
                    m_output.remove(0, i + 1);
                    break;
                }
            }
        }
    }

    void feedBytes(const QByteArray &raw) {
        const QString text = QString::fromUtf8(raw);
        bool dirty = false;
        for (const QChar ch : text) {
            const ushort u = ch.unicode();
            if (m_escState == Normal) {
                if (u == 0x1b) {
                    m_escState = EscStart;
                } else if (u == '\r') {
                    // Carriage return resets only partial line updates if not followed cleanly, ignore standalone CR.
                } else if (u == 0x08 || u == 0x7f) {
                    if (!m_output.isEmpty() && m_output.back() != QLatin1Char('\n')) {
                        m_output.chop(1);
                        dirty = true;
                    }
                } else if (u == '\n' || u == '\t' || u >= 0x20) {
                    m_output.append(ch);
                    dirty = true;
                }
            } else if (m_escState == EscStart) {
                if (u == '[') m_escState = CsiSeq;
                else if (u == ']') m_escState = OscSeq;
                else if (u == '(' || u == ')') m_escState = CsiSeq;
                else m_escState = Normal;
            } else if (m_escState == CsiSeq) {
                if ((u >= '@' && u <= '~') && u != '[') m_escState = Normal;
            } else if (m_escState == OscSeq) {
                if (u == 0x07) m_escState = Normal;
                else if (u == 0x1b) m_escState = OscEsc;
            } else if (m_escState == OscEsc) {
                m_escState = (u == '\\') ? Normal : OscSeq;
            }
        }
        if (dirty) {
            trimBuffer();
            emit outputChanged();
        }
    }

    void onReadyRead() {
        if (m_masterFd < 0) return;
        char buf[4096];
        bool eof = false;
        while (true) {
            const ssize_t n = ::read(m_masterFd, buf, sizeof(buf));
            if (n > 0) {
                feedBytes(QByteArray(buf, static_cast<int>(n)));
            } else if (n == 0) {
                eof = true;
                break;
            } else if (errno == EAGAIN || errno == EWOULDBLOCK) {
                break;
            } else {
                eof = true;
                break;
            }
        }
        if (eof) pollChild();
    }

    void pollChild() {
        if (m_childPid <= 0) return;
        int status = 0;
        const pid_t res = ::waitpid(m_childPid, &status, WNOHANG);
        if (res == m_childPid) {
            m_exitCode = WIFEXITED(status) ? WEXITSTATUS(status) : (WIFSIGNALED(status) ? 128 + WTERMSIG(status) : 1);
            m_childPid = -1;
            m_reapTimer.stop();
            if (m_notifier) {
                m_notifier->setEnabled(false);
                m_notifier->deleteLater();
                m_notifier = nullptr;
            }
            if (m_masterFd >= 0) {
                ::close(m_masterFd);
                m_masterFd = -1;
            }
            appendPlain(QStringLiteral("\n[Kabuk kapandı (kod %1)]\n").arg(m_exitCode));
            emit stateChanged();
        }
    }

    int m_masterFd = -1;
    pid_t m_childPid = -1;
    int m_exitCode = 0;
    QString m_cwd;
    QString m_output;
    EscState m_escState = Normal;
    QSocketNotifier *m_notifier = nullptr;
    QTimer m_reapTimer;
};
