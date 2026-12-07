import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id:dialog
    objectName:"catalogConnectDialog"
    title:"Birleşik abonelik kataloğu"
    modal:true;anchors.centerIn:Overlay.overlay
    width:Math.min(600,Overlay.overlay?Overlay.overlay.width-32:600)
    height:Math.min(670,Overlay.overlay?Overlay.overlay.height-32:670)
    standardButtons:Dialog.Close
    contentItem:ScrollView {
        id:scroll;clip:true;contentWidth:availableWidth
        ScrollBar.vertical.policy:ScrollBar.AlwaysOff;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
        ColumnLayout {
            width:scroll.availableWidth;spacing:14
            Label { text:"Film ve dizilerin, tek katalogda";color:"#eee";font.pixelSize:20;font.weight:Font.Medium;Layout.fillWidth:true;wrapMode:Text.WordWrap }
            Label { text:"Türkiye için platformlara göre arama yap. Eser aynı anda birden fazla servisteyse tek kartta görüntülensin.";color:"#aaa";font.pixelSize:13;Layout.fillWidth:true;wrapMode:Text.WordWrap }
            Label { text:library.catalogStatus;color:"#bbb";font.pixelSize:12;Layout.fillWidth:true;wrapMode:Text.WordWrap;textFormat:Text.PlainText }
            RowLayout {
                Layout.fillWidth:true
                Button { text:"TMDB hesabı aç";onClicked:Qt.openUrlExternally("https://www.themoviedb.org/signup") }
                Button { text:"API ayarlarını aç";onClicked:Qt.openUrlExternally("https://www.themoviedb.org/settings/api") }
            }
            Label { text:"Hesabında Ayarlar → API bölümündeki API Read Access Token değerini buraya gir. Netflix veya diğer servislerin parolasını girme.";color:"#999";font.pixelSize:12;Layout.fillWidth:true;wrapMode:Text.WordWrap }
            TextField { id:token;objectName:"catalogTokenField";Layout.fillWidth:true;placeholderText:"TMDB API Read Access Token";echoMode:TextInput.Password;selectByMouse:true }
            CheckBox { id:rememberToken;text:"Belirteci bu bilgisayarda güvenli kaydet (tek seferlik · 0600)";checked:true;font.pixelSize:12 }
            RowLayout {
                Button { objectName:"catalogConnectButton";text:library.catalogBusy?"Bağlanıyor…":"Bağlan ve Eşitle";enabled:!library.catalogBusy && token.text.trim()!=="";onClicked:{library.connectCatalog(token.text,rememberToken.checked);token.text="";} }
                Button { text:"Bağlantıyı kaldır";enabled:library.catalogConnected;onClicked:library.disconnectCatalog() }
            }
            Label { text:"Kayıtlı oturum seçeneği açıksa belirteç 0600 izniyle yerel oturum dosyasında tutulur; istediğin zaman kaldırabilirsin.";color:"#888";font.pixelSize:11;Layout.fillWidth:true;wrapMode:Text.WordWrap }
            Label { text:"Platformlar · Türkiye";color:"#ddd";font.pixelSize:15;Layout.topMargin:10 }
            Label { visible:library.catalogProviders.length===0;text:"Bağlandıktan sonra bu bölgede katalog verisi bulunan platformlar burada listelenir. Hesabına giriş yaptığın platformlar otomatik seçilir.";color:"#888";font.pixelSize:12;Layout.fillWidth:true;wrapMode:Text.WordWrap }
            Repeater {
                model:library.catalogProviders
                delegate:CheckBox { required property var modelData;Layout.fillWidth:true;text:modelData.name;checked:modelData.selected;enabled:!library.catalogBusy;onClicked:library.selectCatalogProvider(modelData.id,checked);font.pixelSize:13 }
            }
            Label { text:"Ortak Kütüphanede seçili platformların katalogları tek ekranda birleşir ve 'Daha fazla yükle' ile devamı getirilir. Kişisel platform içi izleme listen için sayfa üzerindeki 'Sayfadakileri Aktar' düğmesini kullanabilirsin.";color:"#999";font.pixelSize:11;Layout.fillWidth:true;wrapMode:Text.WordWrap }
            RowLayout {
                Image { source:"assets/tmdb.svg";Layout.preferredWidth:70;Layout.preferredHeight:25;fillMode:Image.PreserveAspectFit }
                Label { text:"This product uses the TMDB API but is not endorsed or certified by TMDB.";color:"#888";font.pixelSize:10;Layout.fillWidth:true;wrapMode:Text.WordWrap }
            }
            Button { text:"İzleme kaynağı verisi: JustWatch";onClicked:Qt.openUrlExternally("https://www.justwatch.com/tr") }
        }
    }
    onClosed:token.text=""
}
