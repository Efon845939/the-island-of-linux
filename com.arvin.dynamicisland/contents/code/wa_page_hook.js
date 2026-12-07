(() => {
    if (window.__efonWaHookInstalled) return;
    window.__efonWaHookInstalled = true;

    const cfg = window.__efonWaConfig || { muteDefaultSound: true, bridgeEnabled: true };
    window.__efonWaConfig = cfg;

    const stats = {
        bootMs: Date.now(),
        hasStore: false,
        storeKeys: [],
        sendModules: {},
        notifEvents: 0,
        msgEvents: 0,
        mutedAudioCount: 0,
        toneHooked: false,
        lastError: ''
    };
    window.__efonWaStats = stats;

    function emit(kind, payload) {
        try {
            if (typeof window.__efonWaEmit === 'function') {
                window.__efonWaEmit(JSON.stringify({ kind, ts: Date.now(), payload }));
            }
        } catch (e) {
            stats.lastError = String(e && e.message ? e.message : e);
        }
    }

    // --- 0. Route external links clicked in WhatsApp Chrome out to Zen Browser ---
    const INTERNAL_WA_HOSTS = new Set(['web.whatsapp.com', 'wa.me', 'api.whatsapp.com', 'chat.whatsapp.com']);
    const recentExternalUrls = new Map();

    function resolveExternalHttpUrl(rawUrl, allowWaHosts = false) {
        const s = String(rawUrl || '').trim();
        if (!s || s.startsWith('#') || /^(?:blob|data|javascript|about|mailto|tel|whatsapp):/i.test(s)) return '';
        let parsed;
        try {
            const baseHref = (location && location.href) ? location.href : 'https://web.whatsapp.com/';
            parsed = new URL(s, baseHref);
        } catch (_e) {
            return '';
        }
        if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return '';
        const host = parsed.hostname.toLowerCase();
        if (host === 'l.wl.co' || host === 'l.whatsapp.net') {
            const unwrapped = parsed.searchParams.get('u');
            if (unwrapped) {
                const deeper = resolveExternalHttpUrl(unwrapped, allowWaHosts);
                if (deeper) return deeper;
            }
        }
        if (host === 'web.whatsapp.com') return '';
        if (!allowWaHosts && INTERNAL_WA_HOSTS.has(host)) return '';
        return parsed.href;
    }

    function dispatchExternalUrl(url) {
        if (!url) return false;
        const now = Date.now();
        const prev = recentExternalUrls.get(url) || 0;
        if (now - prev < 350) return true;
        recentExternalUrls.set(url, now);
        if (recentExternalUrls.size > 64) {
            const oldest = recentExternalUrls.keys().next().value;
            if (oldest) recentExternalUrls.delete(oldest);
        }
        emit('open_external_url', { url });
        return true;
    }

    function installExternalLinkRouter() {
        const origOpen = typeof window.open === 'function' ? window.open.bind(window) : null;
        if (!window.__efonWaOpenWrapped) {
            window.open = function (url, target, features) {
                const ext = resolveExternalHttpUrl(url, true);
                if (ext) {
                    dispatchExternalUrl(ext);
                    return null;
                }
                return origOpen ? origOpen(url, target, features) : null;
            };
            window.__efonWaOpenWrapped = true;
        }

        if (typeof HTMLAnchorElement === 'function' && HTMLAnchorElement.prototype && !HTMLAnchorElement.prototype.__efonClickWrapped) {
            const origAnchorClick = HTMLAnchorElement.prototype.click;
            HTMLAnchorElement.prototype.click = function (...args) {
                const hasDl = typeof this.hasAttribute === 'function' && this.hasAttribute('download');
                if (!hasDl) {
                    const href = this.href || (typeof this.getAttribute === 'function' ? this.getAttribute('href') : '');
                    const ext = resolveExternalHttpUrl(href, false);
                    if (ext) {
                        dispatchExternalUrl(ext);
                        return;
                    }
                }
                return typeof origAnchorClick === 'function' ? origAnchorClick.apply(this, args) : undefined;
            };
            HTMLAnchorElement.prototype.__efonClickWrapped = true;
        }

        if (document && typeof document.addEventListener === 'function' && !document.__efonWaLinkListeners) {
            const handleAnchorEvent = (ev) => {
                if (ev.type === 'click' && ev.button !== 0) return;
                if (ev.type === 'auxclick' && ev.button !== 1) return;
                const tgt = ev.target;
                let anchor = (tgt && typeof tgt.closest === 'function') ? tgt.closest('a[href]') : null;
                if (!anchor && typeof ev.composedPath === 'function') {
                    for (const node of ev.composedPath()) {
                        if (node && node.tagName && String(node.tagName).toUpperCase() === 'A') {
                            const h = node.href || (typeof node.getAttribute === 'function' ? node.getAttribute('href') : '');
                            if (h) { anchor = node; break; }
                        }
                    }
                }
                if (!anchor) return;
                if (typeof anchor.hasAttribute === 'function' && anchor.hasAttribute('download')) return;
                const href = anchor.href || (typeof anchor.getAttribute === 'function' ? anchor.getAttribute('href') : '');
                const ext = resolveExternalHttpUrl(href, false);
                if (!ext) return;
                if (typeof ev.preventDefault === 'function') ev.preventDefault();
                if (typeof ev.stopImmediatePropagation === 'function') ev.stopImmediatePropagation();
                else if (typeof ev.stopPropagation === 'function') ev.stopPropagation();
                dispatchExternalUrl(ext);
            };
            document.addEventListener('click', handleAnchorEvent, true);
            document.addEventListener('auxclick', handleAnchorEvent, true);
            document.__efonWaLinkListeners = true;
        }
    }
    installExternalLinkRouter();

    function safeReq(name) {
        try {
            if (typeof window.require === 'function') return window.require(name);
        } catch (_e) {}
        return null;
    }

    // --- 1. Surgical notification chime mute (leaves voice notes, videos, and calls unmuted) ---
    function hookNotificationTone() {
        const tone = safeReq('WAWebNotificationTone');
        if (tone && typeof tone.playNotification === 'function' && !tone.__efonWrapped) {
            const origPlay = tone.playNotification.bind(tone);
            tone.playNotification = function (...args) {
                if (cfg.muteDefaultSound) {
                    stats.mutedAudioCount += 1;
                    return;
                }
                return origPlay(...args);
            };
            tone.__efonWrapped = true;
            stats.toneHooked = true;
        }
        const bn = safeReq('WAWebBaseNotification');
        if (bn && bn.WABaseNotification && bn.WABaseNotification.prototype && !bn.WABaseNotification.prototype.__efonSoundWrapped) {
            const proto = bn.WABaseNotification.prototype;
            const origShould = proto.shouldPlaySound;
            proto.shouldPlaySound = function (...args) {
                if (cfg.muteDefaultSound) {
                    stats.mutedAudioCount += 1;
                    return false;
                }
                return typeof origShould === 'function' ? origShould.apply(this, args) : true;
            };
            proto.__efonSoundWrapped = true;
        }
        const nh = safeReq('WAWebNotificationHelpers');
        if (nh && typeof nh.shouldPlaySoundGranular === 'function' && !nh.__efonSoundWrapped) {
            const origGranular = nh.shouldPlaySoundGranular.bind(nh);
            nh.shouldPlaySoundGranular = function (...args) {
                if (cfg.muteDefaultSound) {
                    stats.mutedAudioCount += 1;
                    return false;
                }
                return origGranular(...args);
            };
            nh.__efonSoundWrapped = true;
        }
    }

    // --- 2. Resolve WhatsApp Web internal Store modules ---
    function resolveWaEnv() {
        const col = safeReq('WAWebCollections') || null;
        const msgCol = (col && col.Msg) || safeReq('WAWebMsgCollection')?.Msg || safeReq('WAWebMsgCollection')?.default || null;
        const chatCol = (col && col.Chat) || safeReq('WAWebChatCollection')?.Chat || safeReq('WAWebChatCollection')?.default || null;
        const contactCol = (col && col.Contact) || safeReq('WAWebContactCollection')?.Contact || null;
        const ppCol = (col && col.ProfilePicThumb) || safeReq('WAWebProfilePicThumbCollection')?.ProfilePicThumb || null;
        const cmdMod = safeReq('WAWebCmd') || null;
        const cmd = (cmdMod && (cmdMod.Cmd || cmdMod.default)) || cmdMod || null;
        const sendChatAction = safeReq('WAWebSendMsgChatAction') || null;
        const sendTextMod = safeReq('WAWebSendTextMsgChatAction') || null;
        const msgGetters = safeReq('WAWebFrontendMsgGetters') || null;
        const chatGetters = safeReq('WAWebFrontendChatGetters') || null;
        return { col, msgCol, chatCol, contactCol, ppCol, cmd, sendChatAction, sendTextMod, msgGetters, chatGetters };
    }

    function extractVCardContacts(rawBody, formattedName) {
        const text = String(rawBody || '');
        const contacts = [];
        const blocks = /BEGIN:VCARD/i.test(text) ? text.split(/BEGIN:VCARD/i).slice(1) : [text];
        for (const blk of blocks) {
            let fn = '';
            const fnM = blk.match(/(?:^|\r?\n)FN(?:;[^:]*)?:([^\r\n]+)/i);
            if (fnM) fn = fnM[1].trim();
            if (!fn) {
                const nM = blk.match(/(?:^|\r?\n)N(?:;[^:]*)?:([^\r\n]+)/i);
                if (nM) fn = nM[1].split(';').map(s => s.trim()).filter(Boolean).join(' ');
            }
            const phones = [];
            const telRe = /(?:^|\r?\n)TEL(?:;[^:]*)?:([^\r\n]+)/gi;
            let tm;
            while ((tm = telRe.exec(blk)) !== null) {
                const ph = tm[1].trim();
                if (ph && !phones.includes(ph)) phones.push(ph);
            }
            let org = '';
            const orgM = blk.match(/(?:^|\r?\n)ORG(?:;[^:]*)?:([^\r\n]+)/i);
            if (orgM) org = orgM[1].replace(/;/g, ' ').trim();
            if (fn || phones.length) {
                contacts.push({ name: fn || formattedName || 'Kişi', phones, org });
            }
        }
        if (!contacts.length && formattedName) {
            contacts.push({ name: String(formattedName), phones: [], org: '' });
        }
        return contacts;
    }

    function fmtUnixDateTime(sec) {
        const n = Number(sec || 0);
        if (!n || !Number.isFinite(n)) return '';
        try {
            const d = new Date(n > 1e12 ? n : n * 1000);
            const months = ['Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz', 'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara'];
            const hh = String(d.getHours()).padStart(2, '0');
            const mm = String(d.getMinutes()).padStart(2, '0');
            return `${d.getDate()} ${months[d.getMonth()]} ${hh}:${mm}`;
        } catch (_e) {
            return '';
        }
    }

    function fmtDuration(sec) {
        const s = Math.max(0, Math.round(Number(sec || 0)));
        if (!s) return '';
        const m = Math.floor(s / 60);
        const r = s % 60;
        return `${m}:${String(r).padStart(2, '0')}`;
    }

    function contactDisplayName(c) {
        if (!c) return '';
        return String(c.formattedName || c.name || c.verifiedName || c.pushname || c.shortName || '').trim();
    }

    function buildRichMessage(msg, chat, env) {
        const msgId = String(msg?.id?._serialized || msg?.id || '');
        const chatId = String(chat?.id?._serialized || msg?.id?.remote?._serialized || msg?.from?._serialized || '');
        const msgType = String(msg?.type || 'chat');
        const isGroup = chatId.endsWith('@g.us');
        const isChannel = chatId.endsWith('@newsletter');
        const chatTitle = String(
            (env.chatGetters?.getFormattedTitle && chat ? env.chatGetters.getFormattedTitle(chat) : '')
            || chat?.formattedTitle || chat?.name || chat?.contact?.formattedName || chat?.contact?.name || chat?.contact?.pushname || ''
        ).trim();
        let authorId = '';
        try {
            authorId = String(msg?.author?._serialized || msg?.author || '');
        } catch (_e) {}
        let authorName = '';
        if (authorId && env.contactCol && typeof env.contactCol.get === 'function') {
            authorName = contactDisplayName(env.contactCol.get(authorId));
        }
        if (!authorName) authorName = String(msg?.notifyName || '').trim();
        const senderTitle = chatTitle || authorName || 'WhatsApp';

        let bodyText = '';
        let quoteSnippet = '';
        const extra = {};

        const isEvent = msgType === 'event' || msgType === 'event_creation' || msg?.isEventMsg === true || !!msg?.eventName || !!msg?.sharableEventInviteTitle;
        if (msgType === 'poll_creation') {
            const q = String(msg.pollName || msg.body || 'Anket').trim();
            const rawOpts = Array.isArray(msg.pollOptions) ? msg.pollOptions : (msg.pollOptions?.getModelsArray ? msg.pollOptions.getModelsArray() : []);
            const opts = rawOpts.map(o => String(o?.name || o?.optionName || o || '').trim()).filter(Boolean);
            extra.pollQuestion = q;
            extra.pollOptions = opts;
            bodyText = `📊 Anket: ${q}` + (opts.length ? '\n' + opts.slice(0, 6).map(o => `• ${o}`).join('\n') : '');
            quoteSnippet = `Anket: ${q}`;
        } else if (isEvent) {
            const name = String(msg.eventName || msg.sharableEventInviteTitle || msg.name || msg.body || 'Etkinlik').trim();
            const startStr = fmtUnixDateTime(msg.eventStartTime || msg.sharableEventInviteStartTime);
            const endStr = fmtUnixDateTime(msg.eventEndTime || msg.sharableEventInviteEndTime);
            const loc = String(msg.eventLocation?.name || msg.eventLocation?.address || msg.sharableEventInviteLocationName || msg.loc || '').trim();
            const desc = String(msg.eventDescription || msg.sharableEventInviteCaption || msg.description || '').trim();
            const joinLink = String(msg.eventJoinLink || msg.sharableEventInviteCallLink || '').trim();
            const canceled = !!(msg.isEventCanceled || msg.sharableEventInviteIsCanceled);
            const lines = [`${canceled ? '❌ İptal edilen etkinlik' : '📅 Etkinlik'}: ${name}`];
            const metaParts = [];
            if (startStr) metaParts.push(`🕒 ${startStr}${endStr ? ' – ' + endStr : ''}`);
            if (loc) metaParts.push(`📍 ${loc}`);
            if (metaParts.length) lines.push(metaParts.join(' · '));
            if (desc) lines.push(desc);
            if (joinLink) lines.push(joinLink);
            extra.eventName = name;
            extra.eventStart = startStr;
            extra.eventLocation = loc;
            bodyText = lines.join('\n');
            quoteSnippet = `Etkinlik: ${name}`;
        } else if (msgType === 'vcard' || msgType === 'multi_vcard') {
            const list = [];
            if (msgType === 'multi_vcard' && Array.isArray(msg.vcardList)) {
                for (const vc of msg.vcardList) {
                    const parsed = extractVCardContacts(vc?.vcard || vc?.body || vc, vc?.displayName);
                    for (const p of parsed) list.push(p);
                }
            } else {
                const parsed = extractVCardContacts(msg.body, msg.vcardFormattedName);
                for (const p of parsed) list.push(p);
            }
            if (list.length) {
                bodyText = list.slice(0, 5).map(c => {
                    const ph = c.phones && c.phones.length ? ` · 📞 ${c.phones[0]}` : '';
                    const org = c.org ? ` (${c.org})` : '';
                    return `👤 ${c.name}${org}${ph}`;
                }).join('\n');
                if (list.length > 5) bodyText += `\n+${list.length - 5} kişi daha`;
                quoteSnippet = `Kişi: ${list[0].name}`;
            } else {
                bodyText = `👤 Kişi: ${msg.vcardFormattedName || 'Paylaşılan kişi'}`;
                quoteSnippet = bodyText;
            }
        } else if (msgType === 'location' || msgType === 'live_location') {
            const locName = String(msg.loc || msg.name || msg.comment || '').trim();
            const lat = Number(msg.lat);
            const lng = Number(msg.lng);
            const url = (Number.isFinite(lat) && Number.isFinite(lng) && (lat !== 0 || lng !== 0))
                ? `https://maps.google.com/?q=${lat},${lng}` : '';
            bodyText = (msgType === 'live_location' ? '📍 Canlı Konum' : '📍 Konum')
                + (locName ? `: ${locName}` : '')
                + (url ? `\n${url}` : '');
            quoteSnippet = locName ? `Konum: ${locName}` : 'Konum';
        } else if (msgType === 'ptt' || msgType === 'audio') {
            const d = fmtDuration(msg.duration);
            bodyText = (msgType === 'ptt' ? '🎤 Sesli mesaj' : '🎵 Ses') + (d ? ` (${d})` : '');
            quoteSnippet = bodyText;
        } else if (msgType === 'document') {
            const fn = String(msg.filename || 'Belge').trim();
            const cap = String(msg.caption || '').trim();
            bodyText = `📄 ${fn}` + (cap ? `\n${cap}` : '');
            quoteSnippet = fn;
        } else if (msgType === 'image' || msgType === 'video' || msgType === 'sticker' || msgType === 'ptv') {
            const prefix = msgType === 'video' ? '🎬 Video' : (msgType === 'sticker' ? '🧩 Çıkartma' : '📷 Fotoğraf');
            const cap = String(msg.caption || '').trim();
            bodyText = cap ? `${prefix}: ${cap}` : prefix;
            quoteSnippet = cap || prefix;
        } else {
            const txt = String(msg.body || msg.caption || '').trim();
            bodyText = txt || 'Yeni mesaj';
            quoteSnippet = bodyText;
        }

        if (isGroup && authorName && authorName.toLowerCase() !== senderTitle.toLowerCase()) {
            const lines = bodyText.split('\n');
            if (!lines[0].toLowerCase().startsWith(authorName.toLowerCase() + ':')) {
                bodyText = `${authorName}: ${bodyText}`;
            }
        }

        return {
            msgId,
            chatId,
            msgType,
            isGroup,
            isChannel,
            senderTitle,
            authorName,
            bodyText,
            quoteSnippet: quoteSnippet.slice(0, 80),
            tsMs: (Number(msg.t || 0) > 0 ? Number(msg.t) * 1000 : Date.now()),
            extra
        };
    }

    async function blobToDataUrl(blob) {
        if (!blob) return '';
        return await new Promise((resolve) => {
            try {
                const fr = new FileReader();
                fr.onloadend = () => resolve(String(fr.result || ''));
                fr.onerror = () => resolve('');
                fr.readAsDataURL(blob);
            } catch (_e) {
                resolve('');
            }
        });
    }

    async function fetchAvatarDataUrl(msg, chat, env) {
        try {
            const chatId = String(chat?.id?._serialized || msg?.id?.remote?._serialized || '');
            let url = '';
            if (env.ppCol && typeof env.ppCol.get === 'function') {
                let pp = env.ppCol.get(chatId);
                if (!pp && typeof env.ppCol.find === 'function' && chatId) {
                    try { pp = await env.ppCol.find(chatId); } catch (_e) {}
                }
                url = String(pp?.eurl || pp?.imgFull || pp?.img || '');
            }
            if (!url && chat?.contact?.profilePicThumbObj) {
                const p = chat.contact.profilePicThumbObj;
                url = String(p.eurl || p.imgFull || p.img || '');
            }
            if (!url) return '';
            if (url.startsWith('data:')) return url;
            const resp = await fetch(url);
            if (!resp.ok) return '';
            const blob = await resp.blob();
            return await blobToDataUrl(blob);
        } catch (_e) {
            return '';
        }
    }

    async function fetchMediaPreviewDataUrl(msg) {
        try {
            const t = String(msg?.type || '');
            if (!['image', 'sticker', 'video', 'ptv', 'document'].includes(t)) return '';
            if (t === 'document' && !/^image\//i.test(String(msg?.mimetype || ''))) {
                const thumb = String(msg?.body || '');
                return thumb && /^[A-Za-z0-9+/=\r\n]+$/.test(thumb.slice(0, 64)) ? `data:image/jpeg;base64,${thumb.replace(/\s+/g, '')}` : '';
            }
            if ((t === 'image' || t === 'sticker') && typeof msg.downloadMedia === 'function') {
                try {
                    await msg.downloadMedia({ downloadEvenIfExpensive: true, rmrReason: 1 });
                } catch (_e) {}
            }
            const blob = msg?.mediaData?.mediaBlob?._blob || msg?.mediaData?.mediaBlob || null;
            if (blob && typeof blob.size === 'number' && blob.size > 0 && blob.size < 12 * 1024 * 1024) {
                const du = await blobToDataUrl(blob);
                if (du) return du;
            }
            if (typeof msg?.body === 'string' && msg.body.length > 64 && /^[A-Za-z0-9+/=\r\n]+$/.test(msg.body.slice(0, 128))) {
                return `data:image/jpeg;base64,${msg.body.replace(/\s+/g, '')}`;
            }
        } catch (_e) {}
        return '';
    }

    function isChatMuted(chat) {
        if (!chat) return false;
        try {
            if (chat.mute?.isMuted === true) return true;
            const exp = Number(chat.muteExpiration || 0);
            if (exp === -1) return true;
            if (exp > Math.floor(Date.now() / 1000)) return true;
            if (chat.isAutoMuted === true) return true;
        } catch (_e) {}
        return false;
    }

    function findChatByFallback(env, chatId, senderFallback) {
        const cid = String(chatId || '').trim();
        if (cid && env.chatCol) {
            const direct = env.chatCol.get(cid);
            if (direct) return direct;
        }
        const sLow = String(senderFallback || '').trim().toLowerCase();
        if (!sLow || !env.chatCol) return null;
        const chats = env.chatCol.getModelsArray();
        let partial = null;
        for (const c of chats) {
            const title = String(
                (env.chatGetters?.getFormattedTitle ? env.chatGetters.getFormattedTitle(c) : '')
                || c.formattedTitle || c.name || c.contact?.formattedName || c.contact?.name || c.contact?.pushname || ''
            ).trim().toLowerCase();
            if (!title) continue;
            if (title === sLow) return c;
            if (!partial && (title.includes(sLow) || sLow.includes(title))) partial = c;
        }
        return partial;
    }

    const handledMsgIds = new Map();
    function rememberHandled(msgId) {
        if (!msgId) return;
        handledMsgIds.set(msgId, Date.now());
        if (handledMsgIds.size > 300) {
            const oldest = handledMsgIds.keys().next().value;
            if (oldest) handledMsgIds.delete(oldest);
        }
    }

    // --- 3. Wrap Notification to suppress duplicate Chrome native popups when bridge owns alerts ---
    const NativeNotification = window.Notification;
    if (typeof NativeNotification === 'function') {
        const WrappedNotification = function (title, options = {}) {
            stats.notifEvents += 1;
            const tag = String(options?.tag || '');
            emit('native_notif', {
                title: String(title || ''),
                body: String(options?.body || ''),
                tag,
                bridgeActive: !!cfg.bridgeEnabled && stats.hasStore
            });
            if (cfg.bridgeEnabled && stats.hasStore) {
                const dummy = new EventTarget();
                dummy.title = String(title || '');
                dummy.body = String(options?.body || '');
                dummy.tag = tag;
                dummy.close = () => {};
                return dummy;
            }
            return new NativeNotification(title, options);
        };
        WrappedNotification.permission = NativeNotification.permission;
        WrappedNotification.requestPermission = (...a) => NativeNotification.requestPermission(...a);
        Object.setPrototypeOf(WrappedNotification, NativeNotification);
        window.Notification = WrappedNotification;
    }

    // --- 4. Subscribe to Store MsgCollection 'add' ---
    let hooked = false;
    function attachStoreListeners() {
        hookNotificationTone();
        if (hooked) return true;
        const env = resolveWaEnv();
        if (!env.msgCol || !env.chatCol) return false;
        hooked = true;
        stats.hasStore = true;
        stats.storeKeys = env.col ? Object.keys(env.col).slice(0, 60) : [];
        stats.sendModules = {
            sendChatActionKeys: env.sendChatAction ? Object.keys(env.sendChatAction) : [],
            sendTextKeys: env.sendTextMod ? Object.keys(env.sendTextMod) : [],
            toneHooked: stats.toneHooked
        };
        emit('store_ready', { storeKeys: stats.storeKeys, sendModules: stats.sendModules });

        const ignoreTypes = new Set([
            'protocol', 'e2e_notification', 'notification_template', 'gp2',
            'ciphertext', 'revoked', 'reaction', 'poll_update', 'keep_in_chat', 'pinned_message'
        ]);

        env.msgCol.on('add', async (msg) => {
            try {
                hookNotificationTone();
                if (!msg) return;
                const msgId = String(msg?.id?._serialized || '');
                if (!msgId || handledMsgIds.has(msgId)) return;
                if (msg?.id?.fromMe === true || msg?.isFromMe === true) return;
                if (!msg?.isNewMsg) return;
                const remote = String(msg?.id?.remote?._serialized || msg?.from?._serialized || '');
                if (!remote || remote === 'status@broadcast') return;
                const mType = String(msg?.type || '');
                if (ignoreTypes.has(mType)) return;

                rememberHandled(msgId);
                stats.msgEvents += 1;

                // Brief yield so WhatsApp finishes populating pollOptions / event / vcard / media models
                await new Promise(r => setTimeout(r, 140));

                const latestEnv = resolveWaEnv();
                const chat = msg.chat
                    || (latestEnv.msgGetters?.getMaybeChat && latestEnv.msgGetters.getMaybeChat(msg))
                    || (latestEnv.chatCol && latestEnv.chatCol.get(remote))
                    || null;
                if (isChatMuted(chat)) {
                    emit('msg_skipped_muted', { msgId, chatId: remote, msgType: mType });
                    return;
                }
                const info = buildRichMessage(msg, chat, latestEnv);
                const activelyViewingSameChat =
                    document.visibilityState === 'visible' && document.hasFocus() && !!(chat && chat.active);

                const [avatarDataUrl, mediaDataUrl] = await Promise.all([
                    fetchAvatarDataUrl(msg, chat, latestEnv),
                    fetchMediaPreviewDataUrl(msg)
                ]);

                emit('incoming_msg', {
                    ...info,
                    shouldNotify: !activelyViewingSameChat && !!cfg.bridgeEnabled,
                    avatarDataUrl,
                    mediaDataUrl
                });
            } catch (e) {
                stats.lastError = String(e && e.message ? e.message : e);
            }
        });
        attachCallTracking();
        return true;
    }

    // --- 4b. Live VoIP Call & Group Participant Telemetry ---
    const widAvatarCache = new Map();
    const widAvatarPending = new Set();
    const liveAudStreams = new Map();
    let liveBwaSnapshot = { numParticipants: 0, rxPeers: [], tsMs: 0 };
    let hookedCallCollection = false;
    let hookedCallModel = null;
    let callPollTimer = null;
    let lastEmittedCallSig = '';
    let lastTelemetryEmitMs = 0;

    function normalizeWidUser(raw) {
        const s = String(raw?._serialized || (raw && typeof raw.toString === 'function' ? raw.toString() : raw) || '').trim();
        if (!s || s === '[object Object]') return '';
        return s.replace(/:\d+(?=@)/, '');
    }

    function isSelfWid(raw, userUtils, mePrefs) {
        const s = normalizeWidUser(raw);
        if (!s) return false;
        try {
            if (userUtils && typeof userUtils.isMeAccount === 'function' && userUtils.isMeAccount(raw)) return true;
            if (userUtils && typeof userUtils.isSerializedWidMe === 'function' && userUtils.isSerializedWidMe(s)) return true;
            const pn = normalizeWidUser(mePrefs?.getMaybeMePnUser?.() || userUtils?.getMaybeMePnUser?.());
            const lid = normalizeWidUser(mePrefs?.getMaybeMeLidUser?.() || userUtils?.getMaybeMeLidUser?.());
            if ((pn && s === pn) || (lid && s === lid)) return true;
        } catch (_e) {}
        return false;
    }

    function candidateWidsForLookup(jidStr) {
        const out = [];
        const add = (w) => {
            const s = normalizeWidUser(w);
            if (s && !out.includes(s)) out.push(s);
        };
        add(jidStr);
        try {
            const apiContact = safeReq('WAWebApiContact');
            if (apiContact) {
                if (typeof apiContact.getAlternateUserWid === 'function') add(apiContact.getAlternateUserWid(jidStr));
                if (typeof apiContact.getPhoneNumber === 'function') add(apiContact.getPhoneNumber(jidStr));
                if (typeof apiContact.getCurrentLid === 'function') add(apiContact.getCurrentLid(jidStr));
            }
        } catch (_e) {}
        return out;
    }

    function resolveWidDisplayName(jidStr, env) {
        if (!env || !env.contactCol || typeof env.contactCol.get !== 'function') return '';
        for (const cand of candidateWidsForLookup(jidStr)) {
            try {
                const c = env.contactCol.get(cand);
                const nm = contactDisplayName(c);
                if (nm) return nm;
            } catch (_e) {}
        }
        return '';
    }

    function resolveWidPicUrl(jidStr, isSelf, env) {
        try {
            if (isSelf && env?.contactCol && typeof env.contactCol.getMeContact === 'function') {
                const me = env.contactCol.getMeContact();
                const u = String(me?.profilePicThumb?.eurl || me?.profilePicThumb?.__x_eurl || me?.profilePicThumbObj?.eurl || '');
                if (u) return u;
            }
            for (const cand of candidateWidsForLookup(jidStr)) {
                if (env?.ppCol && typeof env.ppCol.get === 'function') {
                    const pp = env.ppCol.get(cand);
                    const u = String(pp?.eurl || pp?.__x_eurl || pp?.imgFull || pp?.img || '');
                    if (u) return u;
                }
                if (env?.contactCol && typeof env.contactCol.get === 'function') {
                    const c = env.contactCol.get(cand);
                    const p = c?.profilePicThumbObj || c?.profilePicThumb;
                    const u = String(p?.eurl || p?.__x_eurl || p?.imgFull || p?.img || '');
                    if (u) return u;
                }
            }
        } catch (_e) {}
        return '';
    }

    function queueWidAvatarFetch(cacheKey, url) {
        if (!url || typeof fetch !== 'function') return '';
        if (url.startsWith('data:')) return url;
        const cached = widAvatarCache.get(cacheKey);
        if (cached && cached.url === url) return cached.dataUrl || '';
        const pendingKey = cacheKey + '|' + url;
        if (widAvatarPending.has(pendingKey)) return '';
        widAvatarPending.add(pendingKey);
        Promise.resolve().then(async () => {
            try {
                const resp = await fetch(url);
                if (!resp.ok) return;
                const blob = await resp.blob();
                const du = await blobToDataUrl(blob);
                if (du) {
                    if (widAvatarCache.size > 64) {
                        const first = widAvatarCache.keys().next().value;
                        if (first) widAvatarCache.delete(first);
                    }
                    widAvatarCache.set(cacheKey, { url, dataUrl: du });
                    scheduleCallEmit(true);
                }
            } catch (_e) {
            } finally {
                widAvatarPending.delete(pendingKey);
            }
        });
        return '';
    }

    function collectIterableEntries(raw) {
        const out = [];
        if (!raw) return out;
        try {
            if (raw instanceof Map) {
                for (const [k, v] of raw.entries()) out.push([k, v]);
                return out;
            }
            if (raw instanceof Set || Array.isArray(raw)) {
                for (const item of raw) {
                    if (Array.isArray(item) && item.length >= 2) out.push([item[0], item[1]]);
                    else if (item && typeof item === 'object' && ('jid' in item || 'participantJid' in item || 'id' in item) && ('state' in item)) {
                        out.push([item.jid || item.participantJid || item.id, item.state]);
                    } else out.push([item, null]);
                }
                return out;
            }
            if (typeof raw.getModelsArray === 'function') {
                for (const m of raw.getModelsArray()) {
                    out.push([m?.id || m?.jid || m, m?.state ?? null]);
                }
                return out;
            }
            if (typeof raw[Symbol.iterator] === 'function') {
                for (const item of raw) {
                    if (Array.isArray(item) && item.length >= 2) out.push([item[0], item[1]]);
                    else out.push([item, null]);
                }
                return out;
            }
            if (typeof raw === 'object') {
                for (const [k, v] of Object.entries(raw)) out.push([k, v]);
            }
        } catch (_e) {}
        return out;
    }

    function parseVoipLogTelemetry(text) {
        if (!text || text.indexOf('voip') < 0) return false;
        const nowMs = Date.now();
        let changed = false;
        const bwaIdx = text.indexOf('BWA rc_data {');
        if (bwaIdx >= 0) {
            const body = text.slice(bwaIdx + 12, bwaIdx + 2048);
            const mNum = body.match(/\bnum_participants:(\d+)/);
            const rx = [];
            const partRe = /participant\s*\{([^}]+)\}/g;
            let pm;
            while ((pm = partRe.exec(body)) !== null) {
                const blk = pm[1];
                if (blk.indexOf('dir:rx') < 0) continue;
                const mPid = blk.match(/\bpid:(\d+)/);
                const mSpk = blk.match(/\bspk_st:(\d+)/);
                const mBps = blk.match(/\baud_bps:(\d+)/);
                rx.push({
                    pid: mPid ? Number(mPid[1]) : rx.length,
                    aud_bps: mBps ? Number(mBps[1]) : 0,
                    speaking: mSpk ? Number(mSpk[1]) > 0 : false,
                });
            }
            rx.sort((a, b) => a.pid - b.pid);
            const numP = mNum ? Math.max(0, Math.min(32, Number(mNum[1]))) : (rx.length ? 1 + rx.length : 0);
            if (numP >= 2 || rx.length > 0) {
                liveBwaSnapshot = { numParticipants: Math.max(numP, 1 + rx.length), rxPeers: rx, tsMs: nowMs };
                changed = true;
            }
        }
        const audMatch = text.match(/aud_str_(\d+):[^\r\n]*JB continuous stats:([^\r\n]+)/);
        if (audMatch) {
            const sid = Number(audMatch[1]);
            const blk = audMatch[2];
            const mPuts = blk.match(/\bjb_puts:\s*(\d+)/);
            const mCng = blk.match(/\bjb_cng:\s*(\d+)/);
            const mDtx = blk.match(/\bis_dtx:\s*(\d+)/);
            if (mPuts && mCng && mDtx) {
                const puts = Number(mPuts[1]);
                const cng = Number(mCng[1]);
                const dtx = Number(mDtx[1]);
                const frac = puts / Math.max(1, puts + cng);
                liveAudStreams.set(sid, {
                    pid: sid,
                    tsMs: nowMs,
                    speech_frac: Math.round(frac * 1000) / 1000,
                    aud_active: (puts >= 6 && frac >= 0.45 && (dtx === 0 || (puts >= 10 && frac >= 0.65))),
                });
                for (const [k, v] of liveAudStreams.entries()) {
                    if (nowMs - v.tsMs > 6000) liveAudStreams.delete(k);
                }
                changed = true;
            }
        }
        return changed;
    }

    function hookVoipLogger() {
        const wl = safeReq('WALogger');
        if (wl && typeof wl.LOG === 'function' && !wl.LOG.__efonVoipWrapped) {
            const origLog = wl.LOG;
            const wrapped = function (...args) {
                try {
                    const parts = [];
                    for (const a of args) {
                        if (Array.isArray(a)) parts.push(a.join(' '));
                        else if (typeof a === 'string') parts.push(a);
                    }
                    const joined = parts.join(' ');
                    if (joined && (joined.includes('BWA rc_data') || joined.includes('aud_str_'))) {
                        if (!hookedCallCollection) attachCallTracking();
                        if (parseVoipLogTelemetry(joined)) scheduleCallEmit(false);
                    }
                } catch (_e) {}
                return origLog.apply(this, args);
            };
            wrapped.__efonVoipWrapped = true;
            wl.LOG = wrapped;
        }
    }

    function buildCallSnapshot() {
        const cc = safeReq('WAWebCallCollection') || safeReq('WAWebCollections')?.WAWebCallCollection || null;
        if (!cc) return { active: false };
        const stateUtils = safeReq('WAWebVoipCallStateUtils');
        const userUtils = safeReq('WAWebUserUtils');
        const mePrefs = safeReq('WAWebUserPrefsMeUser');
        const env = resolveWaEnv();

        let call = cc.activeCall || null;
        if (!call && typeof cc.getModelsArray === 'function') {
            const arr = cc.getModelsArray();
            if (Array.isArray(arr) && arr.length) {
                call = arr.find(c => {
                    if (!c) return false;
                    const st = typeof c.getState === 'function' ? Number(c.getState()) : Number(c.state || 0);
                    return stateUtils?.isCallTerminal ? !stateUtils.isCallTerminal(st) : (st > 0 && st !== 13 && st !== 7);
                }) || null;
            }
        }
        if (!call) return { active: false };
        const st = typeof call.getState === 'function' ? Number(call.getState()) : Number(call.state || 0);
        const isTerminal = stateUtils?.isCallTerminal ? Boolean(stateUtils.isCallTerminal(st)) : (st === 0 || st === 13 || st === 7);
        const isIncomingUnanswered = (st === 3 || st === 8);
        if (isTerminal || isIncomingUnanswered) return { active: false };

        const rawRemoteEntries = [];
        const connectedSet = new Set();
        const activeNonTerminalSet = new Set();
        const allCandidateSet = new Set();
        const TERMINAL_PART_STATES = new Set([0, 4, 5, 6, 10]);

        if (call.isGroup) {
            for (const [k, _v] of collectIterableEntries(call.groupCallParticipantsConnected)) {
                const n = normalizeWidUser(k);
                if (n && !isSelfWid(k, userUtils, mePrefs)) connectedSet.add(n);
            }
            for (const [k, v] of collectIterableEntries(call.groupCallParticipantStates)) {
                const n = normalizeWidUser(k);
                if (!n || isSelfWid(k, userUtils, mePrefs)) continue;
                const rawSt = (v && typeof v === 'object' && 'state' in v) ? v.state : v;
                const pst = Number(rawSt);
                const stLow = String(rawSt || '').toLowerCase();
                if (pst === 1 || stLow === 'connected') connectedSet.add(n);
                else if (Number.isFinite(pst) ? !TERMINAL_PART_STATES.has(pst) : !/invalid|reject|terminat|timed|cancel/.test(stLow)) {
                    activeNonTerminalSet.add(n);
                }
            }
            for (const [k, _v] of collectIterableEntries(call.groupCallParticipants)) {
                const n = normalizeWidUser(k);
                if (!n || isSelfWid(k, userUtils, mePrefs)) continue;
                allCandidateSet.add(n);
            }
            const chosen = connectedSet.size > 0
                ? Array.from(connectedSet)
                : (activeNonTerminalSet.size > 0 ? Array.from(activeNonTerminalSet) : Array.from(allCandidateSet));
            for (const jid of chosen) rawRemoteEntries.push(jid);
        }
        if (rawRemoteEntries.length === 0 && call.peerJid) {
            const pJid = normalizeWidUser(call.peerJid);
            if (pJid && !isSelfWid(call.peerJid, userUtils, mePrefs)) rawRemoteEntries.push(pJid);
        }

        const selfJid = normalizeWidUser(mePrefs?.getMaybeMePnUser?.() || userUtils?.getMaybeMePnUser?.() || mePrefs?.getMaybeMeLidUser?.() || 'wa-self');
        const selfUrl = resolveWidPicUrl(selfJid, true, env);
        const selfAvatarDataUrl = queueWidAvatarFetch('wa-self', selfUrl);
        const participants = [{
            id: 'wa-self',
            jid: selfJid,
            name: 'Sen',
            self: true,
            muted: Boolean(call.selfMicMuted),
            audioLevel: Number(call.selfAudioLevel || 0),
            avatarDataUrl: selfAvatarDataUrl,
        }];

        rawRemoteEntries.forEach((jid, idx) => {
            const peerName = resolveWidDisplayName(jid, env);
            const peerUrl = resolveWidPicUrl(jid, false, env);
            const cacheKey = peerName ? ('wa-person-' + peerName.toLowerCase()) : ('wa-jid-' + jid);
            const peerAvatar = queueWidAvatarFetch(cacheKey, peerUrl);
            let muted = false;
            try {
                muted = typeof call.isParticipantMicMuted === 'function'
                    ? Boolean(call.isParticipantMicMuted(jid))
                    : Boolean(call.peerMicMuted);
            } catch (_e) {
                muted = Boolean(call.peerMicMuted);
            }
            participants.push({
                id: idx === 0 ? 'wa-peer' : ('wa-peer-' + idx),
                jid,
                peerIndex: idx,
                name: peerName || ('Katılımcı ' + (idx + 1)),
                self: false,
                muted,
                avatarDataUrl: peerAvatar,
            });
        });

        let detail = '';
        if (call.isGroup && call.groupJid && env?.chatCol) {
            const gChat = env.chatCol.get(normalizeWidUser(call.groupJid));
            if (gChat) {
                detail = String((env.chatGetters?.getFormattedTitle && env.chatGetters.getFormattedTitle(gChat)) || gChat.formattedTitle || gChat.name || '').trim();
            }
        }
        if (!detail && participants.length > 1) {
            detail = String(participants[1].name || '');
        }

        const nowMs = Date.now();
        const activeAud = Array.from(liveAudStreams.values()).filter(v => (nowMs - v.tsMs) <= 5000).sort((a, b) => a.pid - b.pid);
        const bwaFresh = (nowMs - liveBwaSnapshot.tsMs) <= 10000;
        const rxPeers = activeAud.length > 0 ? activeAud : (bwaFresh ? liveBwaSnapshot.rxPeers : []);
        const bwaTotal = bwaFresh ? liveBwaSnapshot.numParticipants : 0;
        const numParticipants = Math.max(participants.length, bwaTotal, rxPeers.length ? 1 + rxPeers.length : 0);

        return {
            active: true,
            callId: String(call.id || ''),
            state: st,
            isGroup: Boolean(call.isGroup),
            isVideo: Boolean(call.isVideo),
            detail,
            selfMicMuted: Boolean(call.selfMicMuted),
            selfAudioLevel: Number(call.selfAudioLevel || 0),
            peerAudioLevel: Number(call.peerAudioLevel || 0),
            numParticipants,
            participants,
            rxPeers,
            tsMs: nowMs,
        };
    }

    function scheduleCallEmit(force = false) {
        try {
            const snap = buildCallSnapshot();
            if (!snap.active) {
                liveAudStreams.clear();
                liveBwaSnapshot = { numParticipants: 0, rxPeers: [], tsMs: 0 };
                if (lastEmittedCallSig !== '') {
                    lastEmittedCallSig = '';
                    emit('call_state', { active: false, tsMs: Date.now() });
                }
                if (callPollTimer && typeof clearInterval === 'function') {
                    clearInterval(callPollTimer);
                    callPollTimer = null;
                }
                return;
            }
            const nowMs = Date.now();
            const sig = JSON.stringify({
                id: snap.callId,
                st: snap.state,
                num: snap.numParticipants,
                sm: snap.selfMicMuted,
                parts: snap.participants.map(p => [p.jid, p.name, p.muted, Boolean(p.avatarDataUrl)]),
                rx: snap.rxPeers,
            });
            if (force || sig !== lastEmittedCallSig || (nowMs - lastTelemetryEmitMs) >= 1200) {
                if (!force && sig === lastEmittedCallSig && (nowMs - lastTelemetryEmitMs) < 1200) return;
                if (!force && (nowMs - lastTelemetryEmitMs) < 120 && sig !== lastEmittedCallSig && lastEmittedCallSig.startsWith(JSON.stringify({ id: snap.callId, st: snap.state, num: snap.numParticipants }))) {
                    // allow crisp rx rate limit except on participant/mute changes
                }
                lastEmittedCallSig = sig;
                lastTelemetryEmitMs = nowMs;
                emit('call_state', snap);
            }
            if (!callPollTimer && typeof setInterval === 'function') {
                callPollTimer = setInterval(() => scheduleCallEmit(false), 380);
            }
        } catch (e) {
            stats.lastError = String(e && e.message ? e.message : e);
        }
    }

    function attachCallTracking() {
        hookVoipLogger();
        const cc = safeReq('WAWebCallCollection') || safeReq('WAWebCollections')?.WAWebCallCollection || null;
        if (!cc) return;
        const bindCallModel = (call) => {
            if (!call || hookedCallModel === call) return;
            hookedCallModel = call;
            if (typeof call.on === 'function') {
                const evs = [
                    'change:state', 'change:selfMicMuted', 'change:peerMicMuted',
                    'change:groupCallParticipantStates', 'change:groupCallParticipantsConnected',
                    'change:groupCallParticipants', 'state', 'selfMicMuted', 'peerMicMuted',
                    'groupCallParticipantStates', 'groupCallParticipantsConnected'
                ];
                for (const ev of evs) {
                    try { call.on(ev, () => scheduleCallEmit(true)); } catch (_e) {}
                }
            }
            scheduleCallEmit(true);
        };
        if (!hookedCallCollection && typeof cc.on === 'function') {
            hookedCallCollection = true;
            for (const ev of ['change:activeCall', 'activeCall', 'add', 'remove', 'change', 'isInConnectedCall', 'participantsInvited', 'participantRemoved']) {
                try {
                    cc.on(ev, (arg) => {
                        if (cc.activeCall) bindCallModel(cc.activeCall);
                        else if (arg && typeof arg === 'object' && 'peerJid' in arg) bindCallModel(arg);
                        scheduleCallEmit(true);
                    });
                } catch (_e) {}
            }
        }
        if (cc.activeCall) bindCallModel(cc.activeCall);
        else scheduleCallEmit(false);
    }

    const bootPoll = setInterval(() => {
        if (attachStoreListeners()) clearInterval(bootPoll);
    }, 500);
    attachStoreListeners();

    // --- 5. Open chat & Quote-Reply RPC exposed to wa_bridge.py ---
    window.__efonWaOpenChat = async (chatId, senderFallback) => {
        try {
            const env = resolveWaEnv();
            const chat = findChatByFallback(env, chatId, senderFallback);
            if (!chat) return { ok: false, error: 'chat_not_found' };
            if (env.cmd && typeof env.cmd.openChatBottom === 'function') {
                await env.cmd.openChatBottom({ chat });
                return { ok: true, chatId: String(chat.id?._serialized || '') };
            }
            if (env.cmd && typeof env.cmd.openChatAt === 'function') {
                await env.cmd.openChatAt({ chat });
                return { ok: true, chatId: String(chat.id?._serialized || '') };
            }
            return { ok: false, error: 'cmd_open_unavailable' };
        } catch (e) {
            return { ok: false, error: String(e && e.message ? e.message : e) };
        }
    };

    window.__efonWaReply = async (chatId, msgId, text, senderFallback) => {
        try {
            const replyText = String(text || '').trim();
            if (!replyText) return { ok: false, error: 'empty_reply' };
            const env = resolveWaEnv();
            if (!env.chatCol || !env.msgCol || !env.sendTextMod) return { ok: false, error: 'store_not_ready' };

            let quotedMsg = msgId ? env.msgCol.get(String(msgId)) : null;
            let chat = findChatByFallback(env, chatId, senderFallback);
            if (!chat && quotedMsg) {
                const remote = String(quotedMsg?.id?.remote?._serialized || '');
                if (remote) chat = env.chatCol.get(remote);
            }
            if (!chat) return { ok: false, error: 'chat_not_found' };

            if (!quotedMsg) {
                const chatMsgs = typeof chat.getAllMsgs === 'function'
                    ? chat.getAllMsgs()
                    : (chat.msgs && typeof chat.msgs.getModelsArray === 'function' ? chat.msgs.getModelsArray() : []);
                if (msgId) {
                    quotedMsg = chatMsgs.find(m => String(m?.id?._serialized || '') === String(msgId)) || null;
                }
                if (!quotedMsg) {
                    for (let i = chatMsgs.length - 1; i >= 0; i--) {
                        const m = chatMsgs[i];
                        if (m && m.id && !m.id.fromMe && !['protocol', 'e2e_notification', 'gp2', 'revoked'].includes(String(m.type || ''))) {
                            quotedMsg = m;
                            break;
                        }
                    }
                }
            }

            const options = quotedMsg ? { quotedMsg } : {};
            if (typeof env.sendTextMod.sendTextMsgToChat === 'function') {
                await env.sendTextMod.sendTextMsgToChat(chat, replyText, options);
                return { ok: true, quoted: !!quotedMsg, method: 'sendTextMsgToChat' };
            }
            if (typeof env.sendTextMod.createTextMsgData === 'function' && env.sendChatAction && typeof env.sendChatAction.addAndSendMsgToChat === 'function') {
                const msgData = await env.sendTextMod.createTextMsgData(chat, replyText, options);
                await env.sendChatAction.addAndSendMsgToChat(chat, msgData);
                return { ok: true, quoted: !!quotedMsg, method: 'createTextMsgData+addAndSendMsgToChat' };
            }
            return { ok: false, error: 'send_fn_not_found' };
        } catch (e) {
            return { ok: false, error: String(e && e.message ? e.message : e) };
        }
    };

    window.__efonWaSetConfig = (nextCfg) => {
        if (nextCfg && typeof nextCfg === 'object') {
            if (typeof nextCfg.muteDefaultSound === 'boolean') cfg.muteDefaultSound = nextCfg.muteDefaultSound;
            if (typeof nextCfg.bridgeEnabled === 'boolean') cfg.bridgeEnabled = nextCfg.bridgeEnabled;
        }
        hookNotificationTone();
        return cfg;
    };

    window.__efonWaCallState = () => buildCallSnapshot();

    window.__efonWaDiag = () => ({
        stats,
        cfg,
        url: location.href,
        visibility: document.visibilityState,
        hasFocus: document.hasFocus(),
        hasRequire: typeof window.require === 'function'
    });
})();
