# Island Kontrol ve Medya Merkezi

**Island Medya Merkezi yerel bir masaüstü uygulamasıdır.** Uygulama menüsünden bu adla açılır; katalog ve oynatıcı Qt Quick ile çizilir. Kendi arayüzünü tarayıcıda açmaz. Kontrol merkezinin Medya bölümü de aynı pencereye geçer. Eski web arayüzü önceki sürüm yedeğinde saklanır, çalıştırılmaz.

## Kullanım

- **Kaynaklar** ile video/müzik klasörlerini ekle veya Jellyfin hesabınla bağlan.
- Kapak kartını seçerek ayrıntıları aç; **Oynat** veya çift tıkla oynat. Duraklatma, ses, ileri/geri, tam ekran ve SRT/VTT altyazı uygulama içindedir.
- Favoriler, geçmiş ve çalma listeleri bilgisayarında saklanır. Devam konumu oynatıcı hazır olduğunda uygulanır.
- **Ctrl+K** arama alanına gider. Küçük pencerede menü ve katalog kayar; görünür kaydırma çubuğu yoktur.
- **Kontrol merkezi** düğmesi sistem kontrollerine döner. Aynı uygulamayı tekrar açmak mevcut pencereyi öne getirir.

Kaynak üzerinden açılış: `/usr/bin/python3 app.py --media`. `install.py` kullanıcıya özel kontrol ve medya başlatıcılarını atomik kaydeder; eskilerini yedekler. Sistem paketi kurulmaz. Eski `--web` çağrıları da yerel medya uygulamasına yönlenir.

## Abonelikler

Netflix, Disney+, Prime Video, Turkcell TV+ ve S Sport Plus kartları resmî hizmet sayfasını **uygulama içinde** açar. Keşif kaynakları da aynı görünümü kullanır. Kütüphaneye dönmek için üstteki düğmeyi kullan.

Bu sayfalar Chromium/Qt WebEngine ile görüntülenir; uygulamanın kendi kataloğu ve oynatıcısı web sayfası değildir. Hesabına kendin giriş yaparsın. Servis çerezleri ayrı bir uygulama profilinde saklanır; Chrome oturumu kopyalanmaz. Kamera/mikrofon/konum izinleri otomatik verilmez, sertifika hataları kabul edilmez.

Mevcut Chrome kurulumundaki Widevine yolu Qt’ye verilir; yeni CDM indirilmez. **Ücretli hesapla içerik oynatma doğrulanmadı.** DRM, codec, çözünürlük ve Linux kabulü servise bağlıdır. Servis gömülü oynatıcıyı kabul etmezse üstteki **Tarayıcıda aç** kullanıcının seçebileceği yedektir. Abonelik katalogları ve izleme geçmişleri bu yerel kataloğa eşitlenmez.

## Jellyfin

Onaylanan yerel sunucu yalnız `http://localhost:8096` üzerinde çalışır. **Kaynaklar → İlk kurulum** ile sayfasını uygulamada açıp ilk hesabını kendin oluştur; sonra Kaynaklar alanındaki hesap bilgilerinle bağlan. Jellyfin parolası ve API oturum anahtarı yalnız süreç belleğindedir. Uygulama yeniden açıldığında Jellyfin için yeniden giriş gerekir.

Sunucunun `/media` klasörünün bilgisayardaki karşılığı `~/.local/share/efon-control-center/jellyfin/media` dizinidir. Mevcut kişisel klasörlerin konteynere otomatik bağlanmadı. Kullanıcı servisi `efon-jellyfin.service`; imaj gerçek digest’e sabitlenmiştir. LAN ve güvenlik duvarı açılmaz.

Jellyfin/radyo aktarımı gerektiğinde yalnız localhost üzerinde kimlik doğrulamalı küçük bir aktarım köprüsü başlar. Bu köprü web arayüzü veya dosya değiştirme API’si sunmaz. Katalog seçimi, oynatma ve dosya düzenleme yalnız yerel arayüzdedir.

## Kütüphane ve dosyalar

Etiketler GStreamer ile, açıklama/kapaklar yerel NFO ve yan dosyalardan okunur; eksik bilgiler uydurulmaz. Dosya değişiklikleri gecikmeli tarama başlatır. En fazla 5000 dosya, ilk 200 dosyada ayrıntılı metadata, 512 izlenen klasör ve iki dakikalık ek tarama sınırı vardır. Müzik bölümünde iki resmî SomaFM radyo yayını da bulunur. Medya tuşları ve ada bağlantısı standart MPRIS üzerinden çalışır.

**Dosyaları düzenle → Önizleme** yalnız öneri üretir. **Onayla ve düzenle** seçilmeden hiçbir dosya taşınmaz. Var olan hedefin üzerine yazılmaz; son işlem geri alınabilir. Aynı içerikler otomatik silinmez. En fazla 500 öneri; aynı boyut grubundaki ilk 100 ve 512 MB altındaki dosyalar için tam hash kontrolü yapılır.

## Doğrulama

Yeni yerel arayüz gerçek Qt ile 900/1180/1440 pencere genişliklerinde, seçim/favori/liste ve uygulama içi servis sayfasından dönüş açısından sınandı. Bu testte üretilmiş kapaklar ve yerel bir HTTP fixture’ı kullanıldı; gerçek abonelik hesabı kullanılmadı.

Gerçek WAV/WebM çözme, seek, devam, tam ekran çıkış bağlama/geri dönüş ve kapanış; kütüphane/izleme, dosya düzenleme/geri alma; aktarım yetkisi/Host/Origin/Range; Jellyfin protokol fixture’ı ve D-Bus medya tuşları sınandı. Fiziksel hoparlör, bütün kişisel codec’ler ve ücretli servislerin hesapla oynatması ayrıca denenmelidir.

[Qt WebEngine DRM belgesi](https://doc.qt.io/qt-6/qtwebengine-features.html#html5-drm)
