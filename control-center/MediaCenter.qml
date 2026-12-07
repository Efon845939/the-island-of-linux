import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import QtMultimedia
import QtQuick.Window
Item {
 id: media
 property bool standalone: false
 signal controlCenterRequested()
 readonly property string categoryTitle: library.category.indexOf("playlist:")===0 ? library.category.slice(9) : categoryLabels[Math.max(0,categories.indexOf(library.category))]
 function openService(url, title, platformId) {
  if(player.playing)player.pause();
  platformLoader.active=true;
  platformLoader.setSource("PlatformView.qml",{initialUrl:url,serviceName:title,platformId:platformId||""});
 }
 function entryBadge(item) {
  if(!item) return ({text:"",color:"#666"});
  if(item.source==="platform_item") return ({text:item.platformName||"Platform",color:item.platformAccent||"#e5e5ea"});
  if(item.source==="jellyfin") return ({text:"Jellyfin",color:"#30d158"});
  if(item.source==="catalog") {
   const opts=item.launchOptions||[];
   if(opts.length>0) return ({text:opts[0].name+(opts.length>1?" +"+(opts.length-1):""),color:opts[0].accent||"#9b8afb"});
   return ({text:"Katalog",color:"#9b8afb"});
  }
  return ({text:"Yerel",color:"#8e8e93"});
 }
 property var selectedEntry: ({})
 property var categories: ["all","catalog","platforms","movies","series","music","podcast","documentary","education","discovery","jellyfin","favorites","history"]
 property var categoryLabels: ["Ortak Kütüphane","Abonelik kataloğu","Platformlar","Filmler","Diziler","Müzik","Podcast","Belgesel","Eğitim","Keşfet","Jellyfin","Favoriler","Geçmiş"]
 property string currentTitle: ""
 property int pendingResume: -1
 property string playbackError: ""
 function timestamp(ms) {
  const sec=Math.max(0,Math.floor(ms/1000)), hours=Math.floor(sec/3600);
  return (hours?hours+":"+String(Math.floor(sec/60)%60).padStart(2,"0"):Math.floor(sec/60))+":"+String(sec%60).padStart(2,"0");
 }
 function remember() { if(pendingResume<0 && player.source.toString()!=="") library.remember(player.source,player.position,player.duration); }
 function resume() {
  if(pendingResume<0 || !player.seekable || player.duration<=0 || player.mediaStatus!==MediaPlayer.BufferedMedia || player.playbackState!==MediaPlayer.PlayingState)return;
  // Duration and seekable can arrive while the backend is still loading; an early seek is discarded.
  Qt.callLater(function() {
   if(pendingResume<0 || player.mediaStatus!==MediaPlayer.BufferedMedia)return;
   const position=Math.min(pendingResume,Math.max(0,player.duration-1500));
   pendingResume=-1;player.position=position;
  });
 }
 function seekTo(value) { pendingResume=-1;player.position=value; }
 function stopPlayback() { platformLoader.active=false; remember();fullVideo.close();player.stop();player.source="";currentTitle="";pendingResume=-1;library.clearSubtitle();library.reportPlayback(0,0,"stopped",speaker.volume); }
 Connections {
  target:library
  function onChanged() {
   if(media.selectedEntry.id){const updated=library.items.find(function(item){return item.id===media.selectedEntry.id;});if(updated)media.selectedEntry=updated;}
  }
  function onServiceRequested(url,title) { media.openService(url,title); }
  function onControlRequested(action,value) {
   if(action==="play")player.play();else if(action==="pause")player.pause();else if(action==="toggle"){if(player.playing)player.pause();else player.play();}
   else if(action==="stop")media.stopPlayback();else if(action==="volume")speaker.volume=value;else if(action==="seek")media.seekTo(value);
  }
  function onPlayRequested(url,title,position) {
   media.remember();library.clearSubtitle();player.stop();player.source="";
   media.currentTitle=title;media.pendingResume=position;media.playbackError="";
   player.source=url;player.play();
  }
 }
 MediaPlayer {
  id:player;objectName:"libraryPlayer"
  audioOutput: AudioOutput { id:speaker;volume:.7 }
  videoOutput:fullVideo.visible?fullOutput:video
  onPlaybackStateChanged: { if(playbackState===MediaPlayer.PausedState)media.remember();else if(playbackState===MediaPlayer.PlayingState)media.resume(); }
  onSeekableChanged:media.resume()
  onDurationChanged:media.resume()
  onMediaStatusChanged: {
   if(mediaStatus===MediaPlayer.LoadedMedia || mediaStatus===MediaPlayer.BufferedMedia)media.resume();
   if(mediaStatus===MediaPlayer.EndOfMedia){library.remember(source,duration,duration);media.pendingResume=-1;library.advance(1);}
  }
  onErrorOccurred:(error,errorString)=>media.playbackError="Dosya oynatılamadı: "+errorString
 }
 Timer { interval:400;repeat:true;running:media.currentTitle!=="";onTriggered:library.reportPlayback(player.position,player.duration,player.playbackState===MediaPlayer.PlayingState?"playing":player.playbackState===MediaPlayer.PausedState?"paused":"stopped",speaker.volume) }
 Window {
  id:fullVideo;objectName:"fullscreenPlayer";visible:false;color:"black";title:media.currentTitle
  onVisibleChanged:if(visible)showFullScreen()
  VideoOutput { id:fullOutput;objectName:"fullScreenOutput";anchors.fill:parent }
  Text { anchors.horizontalCenter:parent.horizontalCenter;anchors.bottom:parent.bottom;anchors.bottomMargin:65;width:parent.width*.8;text:library.subtitleText;textFormat:Text.PlainText;wrapMode:Text.WordWrap;horizontalAlignment:Text.AlignHCenter;color:"white";font.pixelSize:24;style:Text.Outline;styleColor:"black" }
  Button { text:"Tam ekrandan çık";anchors.right:parent.right;anchors.top:parent.top;anchors.margins:15;onClicked:fullVideo.close() }
  Shortcut { sequence:"Escape";onActivated:fullVideo.close() }
 }
 FileDialog { id:subtitleFile;title:"Altyazı dosyası";nameFilters:["Altyazı (*.srt *.vtt)"];onAccepted:library.loadSubtitle(selectedFile) }
 Timer { interval:5000;repeat:true;running:player.playbackState===MediaPlayer.PlayingState;onTriggered:media.remember() }
 Component.onDestruction: if(library)media.remember()
 component Caption: Label { textFormat:Text.PlainText;color:"#a3a3a3";font.pixelSize:12;wrapMode:Text.WordWrap }
 component Action: Button {
  id:button
  property string iconName:""
  property string hint:""
  property bool prominent:false
  font.pixelSize:12;implicitHeight:34;Layout.minimumHeight:34;implicitWidth:Math.max(34,contentItem.implicitWidth+24);padding:8;hoverEnabled:true
  background:Rectangle { radius:height/2;color:button.prominent?(button.down?"#ffffff":button.hovered?"#ededf2":"#f4f4f6"):(button.down?"#2affffff":button.hovered?"#1fffffff":"#14ffffff");border.color:button.activeFocus?"#aaa":button.prominent?"#ffffff":"#18ffffff";opacity:button.enabled?1:.4 }
  contentItem:RowLayout { spacing:7
   NativeIcon { visible:button.iconName!=="";name:button.iconName;tint:button.prominent?"#0a0a0c":button.enabled?"#e5e5ea":"#666";Layout.preferredWidth:16;Layout.preferredHeight:16 }
   Label { visible:button.text!=="";text:button.text;color:button.prominent?"#0a0a0c":button.enabled?"#f2f2f6":"#666";font.pixelSize:12;font.weight:button.prominent?Font.DemiBold:Font.Normal;Layout.alignment:Qt.AlignHCenter }
  }
  ToolTip.visible:hovered && hint!=="";ToolTip.text:hint
  Accessible.name:text || hint
 }
 component NavItem: Button {
  id:nav
  required property string itemKey
  required property string iconName
  Layout.fillWidth:true;implicitHeight:30;Layout.minimumHeight:30;hoverEnabled:true
  background:Rectangle { radius:11;color:library.category===nav.itemKey?"#24ffffff":nav.hovered?"#12ffffff":"transparent";border.width:1;border.color:library.category===nav.itemKey?"#24ffffff":"transparent" }
  contentItem:RowLayout { spacing:10
   NativeIcon { name:nav.iconName;tint:library.category===nav.itemKey?"#ffffff":"#8a8a93";Layout.preferredWidth:17;Layout.preferredHeight:17 }
   Label { text:nav.text;color:library.category===nav.itemKey?"#ffffff":"#a3a3ac";font.pixelSize:12;font.weight:library.category===nav.itemKey?Font.DemiBold:Font.Normal;Layout.fillWidth:true;elide:Text.ElideRight }
  }
  onClicked:library.category=itemKey
 }
 CatalogConnectDialog { id:catalogConnect }
 FolderDialog { id:folderPicker;title:"Medya klasörünü seç";onAccepted:library.addFolder(selectedFolder) }
 Dialog {
  id:sources;title:"Medya kaynakları";modal:true;anchors.centerIn:Overlay.overlay;width:Math.min(620,media.width+100)
  standardButtons:Dialog.Close
  contentItem:ColumnLayout {
   spacing:14
   Action { text:"Abonelik kataloğunu bağla";iconName:"globe";onClicked:{sources.close();catalogConnect.open();} }
   Label { text:"Yerel klasörler";font.pixelSize:16;color:"#eee" }
   Repeater {
    model:library.roots
    delegate:RowLayout {
     required property string modelData
     Layout.fillWidth:true
     Caption { text:modelData;Layout.fillWidth:true;elide:Text.ElideMiddle;maximumLineCount:2 }
     Action { text:"Listeden çıkar";onClicked:library.removeFolder(modelData) }
    }
   }
   Action { text:"Klasör ekle";onClicked:folderPicker.open() }
   Rectangle { Layout.fillWidth:true;implicitHeight:1;color:"#333" }
   Label { text:"Jellyfin sunucusu";font.pixelSize:16;color:"#eee" }
   Caption { text:"Sunucunu bağla; içeriklerini uygulama içinde izle." }
   TextField { id:server;Layout.fillWidth:true;text:library.jellyfinUrl;placeholderText:"http://localhost:8096";selectByMouse:true }
   TextField { id:username;Layout.fillWidth:true;placeholderText:"Jellyfin kullanıcı adı" }
   TextField { id:password;Layout.fillWidth:true;placeholderText:"Parola · yalnız bu oturum";echoMode:TextInput.Password }
   Caption { text:library.jellyfinStatus;Layout.fillWidth:true }
   RowLayout {
    Action {
     text:library.jellyfinServerState==="needs_setup"?"Kurulumu tamamla":"Bağlan"
     prominent:true
     enabled:!library.jellyfinBusy
     onClicked:{
      if(library.jellyfinServerState==="needs_setup") library.quickSetupJellyfin(server.text,username.text,password.text);
      else library.loginJellyfin(server.text,username.text,password.text);
      password.text="";
     }
    }
    Action { text:"Medya klasörü";onClicked:library.openJellyfinMediaFolder() }
    Action { text:"Kataloğu yenile";visible:library.jellyfinConnected;onClicked:library.refreshJellyfin() }
    Action { text:"Çıkış";visible:library.jellyfinConnected;onClicked:library.logoutJellyfin() }
   }
   RowLayout {
    Action { text:"Adresi kaydet";onClicked:{library.setJellyfinUrl(server.text);library.probeJellyfin();} }
    Action { text:"Web arayüzü";onClicked:if(library.setJellyfinUrl(server.text)){sources.close();media.openService(library.jellyfinUrl,"Jellyfin");} }
   }
  }
 }
 Dialog { id:newList;title:"Çalma listesi";modal:true;anchors.centerIn:Overlay.overlay;standardButtons:Dialog.Ok|Dialog.Cancel
  TextField { id:listName;placeholderText:"Liste adı";width:280 }
  onAccepted:{library.createPlaylist(listName.text);listName.text="";}
 }
 Dialog { id:organizer;title:"Dosya düzenleme";modal:true;anchors.centerIn:Overlay.overlay;width:Math.min(700,media.width+100);height:450;standardButtons:Dialog.Close
  ColumnLayout { anchors.fill:parent
   Caption { text:"Önce önerileri kontrol et. Onaydan sonra taşınır; kopyalar silinmez.";Layout.fillWidth:true }
   RowLayout { Action { text:"Önizleme";enabled:!library.organizationBusy;onClicked:library.previewOrganization() } Action { text:"Onayla ve düzenle";enabled:library.organization.length>0;onClicked:library.applyOrganization() } Action { text:"Geri al";onClicked:library.undoOrganization() } }
   Caption { text:library.organizationStatus;Layout.fillWidth:true }
   ListView { Layout.fillWidth:true;Layout.fillHeight:true;clip:true;model:library.organization
    delegate:ItemDelegate { required property var modelData;width:ListView.view.width;height:90
     contentItem:Caption { text:modelData.old+"\n→ "+modelData.new+(modelData.duplicate?"\nAynı içerik: "+modelData.duplicate:"");elide:Text.ElideMiddle }
    }
   }
  }
 }
 RowLayout {
  anchors.fill:parent;spacing:0
  Rectangle {
   Layout.preferredWidth:media.standalone?192:156;Layout.fillHeight:true;color:"#0b0b0e"
   ScrollView {
    id:navScroll;anchors.fill:parent;anchors.margins:11;clip:true;contentWidth:availableWidth
    ScrollBar.vertical.policy:ScrollBar.AlwaysOff;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
   ColumnLayout {
    width:navScroll.availableWidth;height:Math.max(implicitHeight,navScroll.availableHeight);spacing:3
    RowLayout {
     Layout.topMargin:4;Layout.bottomMargin:8;spacing:10
     NativeIcon { name:"library";tint:"#eee";Layout.preferredWidth:25;Layout.preferredHeight:25 }
     ColumnLayout { spacing:2
      Label { text:"Island";color:"#f2f2f2";font.pixelSize:21;font.weight:Font.DemiBold }
      Caption { text:"Medya Merkezi";font.pixelSize:11 }
     }
    }
    Repeater {
     model:[{key:"all",title:"Ortak Kütüphane",icon:"library"},{key:"catalog",title:"Abonelik kataloğu",icon:"globe"},{key:"favorites",title:"Favoriler",icon:"heart"},{key:"history",title:"Son oynatılan",icon:"history"}]
     delegate:NavItem { required property var modelData;itemKey:modelData.key;text:modelData.title;iconName:modelData.icon }
    }
    Caption { text:"KOLEKSİYON";font.pixelSize:9;font.letterSpacing:1.4;Layout.topMargin:10;Layout.bottomMargin:4;Layout.leftMargin:10 }
    Repeater {
     model:[{key:"movies",title:"Filmler",icon:"film"},{key:"series",title:"Diziler",icon:"tv"},{key:"music",title:"Müzik ve radyo",icon:"music"},{key:"podcast",title:"Podcast",icon:"music"},{key:"documentary",title:"Belgeseller",icon:"globe"},{key:"education",title:"Eğitim",icon:"library"},{key:"discovery",title:"Keşfet",icon:"globe"},{key:"jellyfin",title:"Jellyfin",icon:"server"}]
     delegate:NavItem { required property var modelData;itemKey:modelData.key;text:modelData.title;iconName:modelData.icon }
    }
    Item { Layout.fillHeight:true;Layout.minimumHeight:4 }
    ComboBox { Layout.fillWidth:true;model:["Çalma listeleri"].concat(library.playlistNames);onActivated:if(currentIndex>0)library.category="playlist:"+currentText;font.pixelSize:12 }
    Action { text:"Yeni liste";iconName:"plus";implicitHeight:31;Layout.minimumHeight:31;Layout.fillWidth:true;onClicked:newList.open() }
    Action { text:"Katalog bağlantısı";iconName:"globe";implicitHeight:31;Layout.minimumHeight:31;Layout.fillWidth:true;onClicked:catalogConnect.open() }
    Action { text:"Kaynaklar";iconName:"folder";implicitHeight:31;Layout.minimumHeight:31;Layout.fillWidth:true;onClicked:sources.open() }
    Action { text:"Dosyaları düzenle";iconName:"settings";implicitHeight:31;Layout.minimumHeight:31;Layout.fillWidth:true;onClicked:organizer.open() }
    Action { text:"Kontrol merkezi";iconName:"back";implicitHeight:31;Layout.minimumHeight:31;visible:media.standalone;Layout.fillWidth:true;Layout.topMargin:4;onClicked:media.controlCenterRequested() }
   }
   }
  }
  Rectangle { Layout.preferredWidth:1;Layout.fillHeight:true;color:"#14ffffff" }
  ColumnLayout {
   Layout.fillWidth:true;Layout.fillHeight:true;Layout.margins:media.standalone?28:18;spacing:20
   RowLayout {
    Layout.fillWidth:true;spacing:18
    ColumnLayout {
     spacing:5
     Label { text:media.categoryTitle;color:"#f0f0f0";font.pixelSize:28;font.weight:Font.DemiBold }
     Caption { text:library.category==="all"?("Netflix, Disney+, Prime Video, tabii, Jellyfin ve yerel arşivin · "+(library.connectedPlatformCount>0?library.connectedPlatformCount+" platform bağlı":"hesap ekle")):library.category==="catalog"?"Türkiye · Seçtiğin platformlarda":library.category==="jellyfin"?library.jellyfinStatus:library.items.length+" içerik";font.pixelSize:12 }
    }
    Item { Layout.fillWidth:true }
    TextField {
     id:searchField;objectName:"mediaSearch";Layout.preferredWidth:Math.min(275,media.width*.28);implicitHeight:38
     placeholderText:"Kütüphanede ara";placeholderTextColor:"#737373";color:"#e1e1e1";selectByMouse:true;font.pixelSize:13;leftPadding:15;rightPadding:12
     background:Rectangle { color:"#121319";radius:19;border.color:searchField.activeFocus?"#55ffffff":"#1bffffff" }
     onTextChanged:library.query=text
    }
    Action { iconName:"refresh";hint:"Kütüphaneyi yenile";enabled:!library.busy;onClicked:{library.rescan();library.refreshJellyfin();library.refreshCatalog();} }
   }
   Rectangle {
    id:jellyfinTopBar
    objectName:"jellyfinControlBar"
    visible:library.category==="jellyfin"
    Layout.fillWidth:true;implicitHeight:52;radius:15;color:"#0e0f13";border.width:1;border.color:"#1bffffff"
    RowLayout {
     anchors.fill:parent;anchors.leftMargin:14;anchors.rightMargin:14;spacing:10
     Rectangle {
      width:8;height:8;radius:4
      color:library.jellyfinConnected?"#30d158":library.jellyfinServerState==="needs_setup"?"#f0c36d":library.jellyfinServerState==="offline"?"#e0524a":"#9ca3af"
     }
     ColumnLayout {
      Layout.fillWidth:true;spacing:1
      Label {
       text:library.jellyfinConnected?("Bağlı · "+(library.jellyfinUsername||"Jellyfin")):(library.jellyfinServerState==="needs_setup"?"Yerel Jellyfin kurulumu hazır":library.jellyfinServerState==="offline"?"Jellyfin sunucusuna erişilemiyor":"Jellyfin sunucusu")
       color:"#f2f2f6";font.pixelSize:13;font.weight:Font.DemiBold;elide:Text.ElideRight;Layout.fillWidth:true
      }
      Caption { text:library.jellyfinUrl+" · "+library.jellyfinStatus;font.pixelSize:11;elide:Text.ElideRight;Layout.fillWidth:true }
     }
     Action { text:"Medya Klasörü";iconName:"folder";hint:library.jellyfinMediaDir;onClicked:library.openJellyfinMediaFolder() }
     Action { text:"Kütüphaneyi Tara";iconName:"refresh";visible:library.jellyfinConnected;enabled:!library.jellyfinBusy;onClicked:library.scanJellyfinLibrary() }
     Action { text:"Web Paneli";iconName:"globe";onClicked:if(library.setJellyfinUrl(library.jellyfinUrl))media.openService(library.jellyfinUrl,"Jellyfin") }
     Action { text:"Çıkış";visible:library.jellyfinConnected;onClicked:library.logoutJellyfin() }
    }
   }
   ColumnLayout {
    id:platformHub
    objectName:"unifiedPlatformsBar"
    visible:library.category==="all" || library.category==="platforms";Layout.fillWidth:true;spacing:10
    RowLayout {
     Layout.fillWidth:true;spacing:8
     Label { text:"Platform Hesapların";color:"#d4d4dc";font.pixelSize:13;font.weight:Font.DemiBold;Layout.fillWidth:true }
     Caption { text:library.connectedPlatformCount+" / "+library.platformAccounts.length+" bağlı";font.pixelSize:11;color:"#8a8a93" }
     Action {
      text:library.catalogConnected?"TMDB Kataloğu Bağlı ✓":"TMDB Tam Kataloğu Bağla"
      iconName:"globe";implicitHeight:28;Layout.minimumHeight:28;font.pixelSize:11
      onClicked:catalogConnect.open()
     }
    }
    RowLayout {
     Layout.fillWidth:true;spacing:8
     Repeater {
      model:library.platformAccounts
      delegate:Button {
       required property var modelData
       Layout.fillWidth:true;Layout.preferredWidth:1;implicitHeight:66;hoverEnabled:true
       background:Rectangle {
        radius:14
        color:parent.down?"#242630":parent.hovered?"#1a1c24":"#111218"
        border.width:1
        border.color:modelData.connected?"#4430d158":parent.hovered?"#32ffffff":"#1affffff"
       }
       contentItem:Column {
        spacing:4;anchors.centerIn:parent
        RowLayout {
         anchors.horizontalCenter:parent.horizontalCenter;spacing:6
         Rectangle { width:7;height:7;radius:3.5;color:modelData.connected?"#30d158":modelData.accent;opacity:modelData.connected?1:0.55 }
         Label { text:modelData.name;color:"#f2f2f6";font.pixelSize:13;font.weight:Font.DemiBold }
        }
        Label {
         anchors.horizontalCenter:parent.horizontalCenter
         text:modelData.connected?(modelData.savedCount>0?("Bağlı · "+modelData.savedCount+" kayıt"):"Oturum bağlı"):(modelData.savedCount>0?(modelData.savedCount+" kayıt · Giriş yap"):"Giriş yap ve aktar")
         color:modelData.connected?"#9be7b3":"#8a8a93";font.pixelSize:10
        }
       }
       onClicked:media.openService(modelData.url,modelData.name,modelData.id)
      }
     }
    }
    Flickable {
     visible:library.category==="all"
     Layout.fillWidth:true;implicitHeight:32;clip:true;contentWidth:chipRow.implicitWidth;contentHeight:32
     boundsBehavior:Flickable.StopAtBounds
     Row {
      id:chipRow;spacing:6
      Repeater {
       model:[{key:"",label:"Tümü"},{key:"subscriptions",label:"Aboneliklerim"},{key:"netflix",label:"Netflix"},{key:"disney",label:"Disney+"},{key:"prime",label:"Prime Video"},{key:"tabii",label:"tabii"},{key:"tvplus",label:"TV+"},{key:"ssport",label:"S Sport+"},{key:"jellyfin",label:"Jellyfin"},{key:"local",label:"Yerel"}]
       delegate:Button {
        required property var modelData
        readonly property bool selected:library.sourceFilter===modelData.key
        implicitHeight:30;padding:10;hoverEnabled:true
        background:Rectangle {
         radius:15
         color:selected?"#f4f4f6":parent.hovered?"#1effffff":"#12ffffff"
         border.width:1;border.color:selected?"#ffffff":"#18ffffff"
        }
        contentItem:Label { text:modelData.label;color:selected?"#0a0a0c":"#d4d4dc";font.pixelSize:11;font.weight:selected?Font.DemiBold:Font.Normal;verticalAlignment:Text.AlignVCenter }
        onClicked:library.sourceFilter=modelData.key
       }
      }
     }
    }
   }
   RowLayout {
    Layout.fillWidth:true;Layout.fillHeight:true;spacing:22
    Item {
     Layout.fillWidth:true;Layout.fillHeight:true
     GridView {
      id:catalog;objectName:"nativeCatalog";anchors.fill:parent;clip:true;model:library.items
      readonly property int columns:Math.max(2,Math.floor(width/158))
      cellWidth:width/columns;cellHeight:235
      ScrollBar.vertical:ScrollBar { policy:ScrollBar.AlwaysOff }
      delegate:Item {
       required property var modelData
       width:catalog.cellWidth;height:catalog.cellHeight
       Button {
        id:entry;objectName:"catalogEntry";anchors.left:parent.left;anchors.right:parent.right;anchors.top:parent.top;anchors.rightMargin:12;height:220
        padding:0;hoverEnabled:true
        Accessible.name:modelData.name
        background:Item {}
        contentItem:Column {
         spacing:10
         Rectangle {
          width:entry.width;height:167;radius:12;color:entry.hovered?"#292929":"#1c1c1c";border.color:media.selectedEntry.id===modelData.id?"#777":entry.hovered?"#444":"#2c2c2c";clip:true
          Image { anchors.fill:parent;anchors.margins:1;source:modelData.cover || "";fillMode:Image.PreserveAspectCrop;asynchronous:true }
          Canvas {
           anchors.fill:parent;visible:!!modelData.cover
           onWidthChanged:requestPaint();onHeightChanged:requestPaint()
           onPaint:{
            const c=getContext("2d"),r=12,w=width,h=height;c.reset();c.fillStyle="#060608";
            c.beginPath();c.moveTo(0,0);c.lineTo(r,0);c.quadraticCurveTo(0,0,0,r);c.closePath();c.fill();
            c.beginPath();c.moveTo(w,0);c.lineTo(w,r);c.quadraticCurveTo(w,0,w-r,0);c.closePath();c.fill();
            c.beginPath();c.moveTo(0,h);c.lineTo(0,h-r);c.quadraticCurveTo(0,h,r,h);c.closePath();c.fill();
            c.beginPath();c.moveTo(w,h);c.lineTo(w-r,h);c.quadraticCurveTo(w,h,w,h-r);c.closePath();c.fill();
           }
          }
          NativeIcon { anchors.centerIn:parent;width:36;height:36;name:modelData.category==="music"?"music":modelData.source==="discovery"?"globe":"film";tint:"#555";visible:!modelData.cover }
          Rectangle {
           readonly property var badge:media.entryBadge(modelData)
           visible:badge.text!==""
           anchors.left:parent.left;anchors.top:parent.top;anchors.margins:7
           height:20;width:badgeRow.implicitWidth+12;radius:10
           color:"#cc090a0d";border.width:1;border.color:"#26ffffff"
           RowLayout {
            id:badgeRow;anchors.centerIn:parent;spacing:5
            Rectangle { width:6;height:6;radius:3;color:parent.parent.badge.color }
            Label { text:parent.parent.badge.text;color:"#f2f2f6";font.pixelSize:10;font.weight:Font.Medium }
           }
          }
          Rectangle {
           anchors.right:parent.right;anchors.bottom:parent.bottom;anchors.margins:9;width:27;height:27;radius:13.5;color:"#dce0df";visible:entry.hovered
           NativeIcon { anchors.centerIn:parent;width:14;height:14;name:"play";tint:"#161616" }
          }
         }
         Label { width:entry.width;text:modelData.name;textFormat:Text.PlainText;color:"#e5e5e5";font.pixelSize:13;font.weight:Font.Medium;elide:Text.ElideRight }
         Label { width:entry.width;text:[modelData.artist || modelData.kind,modelData.favorite?"Favori":""].filter(Boolean).join(" · ");textFormat:Text.PlainText;color:"#858585";font.pixelSize:11;elide:Text.ElideRight }
        }
        onClicked:{media.selectedEntry=modelData;library.fetchCover(modelData.id);}
        onDoubleClicked:library.playId(modelData.id)
        onPressAndHold:library.playId(modelData.id)
        ToolTip.visible:hovered;ToolTip.text:modelData.name
       }
      }
      footer:Item {
       width:catalog.width;height:(library.catalogHasMore && (library.category==="all" || library.category==="catalog") && library.sourceFilter==="")?54:0
       visible:height>0
       Action {
        anchors.centerIn:parent
        text:library.catalogBusy?"Yükleniyor…":"Daha fazla içerik yükle"
        iconName:"plus";enabled:!library.catalogBusy
        onClicked:library.loadMoreCatalog()
       }
      }
     }
     Rectangle {
      id:jellyfinEmptyCard
      objectName:"jellyfinEmptyPanel"
      anchors.centerIn:parent
      width:Math.min(470,parent.width-24)
      implicitHeight:jfPanelCol.implicitHeight+40
      radius:20;color:"#0e0f13";border.width:1;border.color:"#1effffff"
      visible:catalog.count===0 && library.category==="jellyfin" && !library.query
      ColumnLayout {
       id:jfPanelCol
       anchors.fill:parent;anchors.margins:20;spacing:12
       RowLayout {
        spacing:10
        Rectangle { width:40;height:40;radius:12;color:"#191b22";border.color:"#26ffffff";NativeIcon { anchors.centerIn:parent;width:20;height:20;name:"server";tint:"#e5e5ea" } }
        ColumnLayout {
         Layout.fillWidth:true;spacing:2
         Label {
          text:library.jellyfinConnected?"Jellyfin Kütüphanesi Boş":library.jellyfinServerState==="needs_setup"?"Jellyfin İlk Kurulum":library.jellyfinServerState==="offline"?"Yerel Jellyfin Kapalı":"Jellyfin Hesabına Bağlan"
          color:"#f2f2f6";font.pixelSize:18;font.weight:Font.DemiBold;Layout.fillWidth:true
         }
         Caption {
          text:library.jellyfinConnected?"Bağlantı aktif · Medya ekleyip taratabilirsin.":library.jellyfinServerState==="needs_setup"?"Tek adımda yerel Jellyfin yöneticisi ve /media kütüphanesi oluşturulur.":library.jellyfinServerState==="offline"?"Konteyner servisi kapalı görünüyor; buradan başlatabilir veya farklı sunucu girebilirsin.":"Kayıtlı Jellyfin hesabınla kütüphaneni uygulama içinde aç."
          Layout.fillWidth:true;font.pixelSize:12
         }
        }
       }
       ColumnLayout {
        visible:!library.jellyfinConnected
        Layout.fillWidth:true;spacing:8
        TextField {
         id:jfUrlInput;Layout.fillWidth:true;implicitHeight:36;text:library.jellyfinUrl;placeholderText:"http://localhost:8096";color:"#f0f0f4";placeholderTextColor:"#73737a";selectByMouse:true;leftPadding:12;rightPadding:12
         background:Rectangle { radius:10;color:"#14151b";border.color:jfUrlInput.activeFocus?"#55ffffff":"#1cffffff" }
        }
        TextField {
         id:jfUserInput;visible:library.jellyfinServerState!=="offline";Layout.fillWidth:true;implicitHeight:36;text:library.jellyfinUsername || "efon";placeholderText:"Kullanıcı adı (ör. efon)";color:"#f0f0f4";placeholderTextColor:"#73737a";selectByMouse:true;leftPadding:12;rightPadding:12
         background:Rectangle { radius:10;color:"#14151b";border.color:jfUserInput.activeFocus?"#55ffffff":"#1cffffff" }
        }
        TextField {
         id:jfPassInput;visible:library.jellyfinServerState!=="offline";Layout.fillWidth:true;implicitHeight:36;placeholderText:library.jellyfinServerState==="needs_setup"?"Yeni yönetici parolası belirle":"Parola";echoMode:TextInput.Password;color:"#f0f0f4";placeholderTextColor:"#73737a";selectByMouse:true;leftPadding:12;rightPadding:12
         background:Rectangle { radius:10;color:"#14151b";border.color:jfPassInput.activeFocus?"#55ffffff":"#1cffffff" }
         onAccepted:{
          if(library.jellyfinServerState==="needs_setup") library.quickSetupJellyfin(jfUrlInput.text,jfUserInput.text,jfPassInput.text);
          else library.loginJellyfin(jfUrlInput.text,jfUserInput.text,jfPassInput.text);
          jfPassInput.text="";
         }
        }
       }
       Caption { visible:library.jellyfinConnected;text:"Klasör yolu: "+library.jellyfinMediaDir+"\nFilm/dizi/müziklerini bu klasöre koyup 'Kütüphaneyi Tara'ya bas ya da Web Panelinden ek klasörler tanımla.";Layout.fillWidth:true;font.pixelSize:12 }
       Caption { visible:library.jellyfinStatus!=="";text:library.jellyfinStatus;color:"#a6b0bf";Layout.fillWidth:true;font.pixelSize:12 }
       RowLayout {
        Layout.fillWidth:true;spacing:8
        Action {
         visible:library.jellyfinServerState==="offline" && !library.jellyfinConnected
         text:"Sunucuyu Başlat";prominent:true;enabled:!library.jellyfinBusy
         onClicked:library.startLocalJellyfinService()
        }
        Action {
         visible:library.jellyfinServerState==="offline" && !library.jellyfinConnected
         text:"Tekrar Denetle";enabled:!library.jellyfinBusy
         onClicked:{if(library.setJellyfinUrl(jfUrlInput.text))library.probeJellyfin();}
        }
        Action {
         visible:library.jellyfinServerState!=="offline" && !library.jellyfinConnected
         text:library.jellyfinServerState==="needs_setup"?"Kurulumu Tamamla ve Bağlan":"Bağlan"
         prominent:true;enabled:!library.jellyfinBusy
         onClicked:{
          if(library.jellyfinServerState==="needs_setup") library.quickSetupJellyfin(jfUrlInput.text,jfUserInput.text,jfPassInput.text);
          else library.loginJellyfin(jfUrlInput.text,jfUserInput.text,jfPassInput.text);
          jfPassInput.text="";
         }
        }
        Action {
         visible:library.jellyfinConnected
         text:"Medya Klasörünü Aç";iconName:"folder";prominent:true
         onClicked:library.openJellyfinMediaFolder()
        }
        Action {
         visible:library.jellyfinConnected
         text:"Kütüphaneyi Tara";iconName:"refresh";enabled:!library.jellyfinBusy
         onClicked:library.scanJellyfinLibrary()
        }
        Action {
         text:"Web Paneli";iconName:"globe"
         onClicked:if(library.setJellyfinUrl(jfUrlInput.text))media.openService(library.jellyfinUrl,"Jellyfin")
        }
       }
      }
     }
     Column {
      anchors.centerIn:parent;width:Math.min(460,parent.width-30);spacing:16;visible:catalog.count===0 && !jellyfinEmptyCard.visible
      Rectangle { anchors.horizontalCenter:parent.horizontalCenter;width:72;height:72;radius:22;color:"#14151b";border.color:"#1fffffff"
       NativeIcon { anchors.centerIn:parent;width:30;height:30;name:library.category==="favorites"?"heart":library.category==="all"?"library":"folder";tint:"#a4a4a4" }
      }
      Label { width:parent.width;text:library.catalogBusy && library.category==="catalog"?"Katalog hazırlanıyor":library.category==="catalog" && !library.catalogConnected?"Aboneliklerini bir araya getir":library.busy?"Kütüphane hazırlanıyor":library.query?"Sonuç bulunamadı":(library.category==="all" && library.sourceFilter!=="")?"Bu kaynakta henüz içerik yok":library.category==="all"?"Ortak kütüphanen burada toplanır":library.roots.length?"Burada henüz içerik yok":"Kütüphanen burada başlıyor";color:"#ddd";font.pixelSize:20;font.weight:Font.Medium;horizontalAlignment:Text.AlignHCenter;wrapMode:Text.WordWrap }
      Caption { width:parent.width;text:library.category==="catalog"?library.catalogStatus:library.query?"Başka bir başlık, sanatçı veya tür dene.":(library.category==="all" && library.sourceFilter!=="")?"İlgili platforma giriş yapıp 'Sayfadakileri Aktar'a bas ya da tüm kaynaklara dön.":library.category==="all"?"Yukarıdaki platformlara girip 'Sayfadakileri Aktar' ile gördüklerini ekleyebilir, TMDB ile tam kataloğu bağlayabilir veya yerel klasör / Jellyfin ekleyebilirsin.":library.roots.length?"Farklı bir kategori seçebilir veya kaynaklarını kontrol edebilirsin.":"Film ve müzik klasörlerini ekle ya da Jellyfin kütüphaneni bağla.";horizontalAlignment:Text.AlignHCenter;color:"#888";font.pixelSize:13 }
      Row {
       anchors.horizontalCenter:parent.horizontalCenter;spacing:8
       Action { visible:library.category==="all" && library.sourceFilter!=="";text:"Tümünü göster";prominent:true;onClicked:library.sourceFilter="" }
       Action { visible:!library.query && (library.category==="catalog" || (library.category==="all" && library.sourceFilter===""));text:"TMDB bağlantısı";iconName:"globe";prominent:library.category==="all";onClicked:catalogConnect.open() }
       Action { visible:!library.query && library.category!=="catalog" && library.sourceFilter==="";text:"Kaynak ekle";iconName:"plus";onClicked:sources.open() }
      }
     }
    }
    Rectangle {
     visible:!!media.selectedEntry.id || media.currentTitle!==""
     Layout.preferredWidth:Math.min(310,media.width*.32);Layout.fillHeight:true;color:"#0e0f13";radius:16;border.color:"#1bffffff"
     ScrollView {
      id:playerScroll;anchors.fill:parent;anchors.margins:16;clip:true;contentWidth:availableWidth
      ScrollBar.vertical.policy:ScrollBar.AlwaysOff;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
      ColumnLayout {
       width:playerScroll.availableWidth;spacing:13
       RowLayout {
        Layout.fillWidth:true
        Caption { text:media.currentTitle?"ŞİMDİ OYNATILIYOR":"SEÇİLEN İÇERİK";font.pixelSize:9;font.letterSpacing:1.2;Layout.fillWidth:true }
        Action { iconName:"close";hint:"Ayrıntıyı kapat";visible:media.currentTitle==="";implicitHeight:28;onClicked:media.selectedEntry=({}) }
       }
       Label { text:media.currentTitle || media.selectedEntry.name || "Oynatıcı";textFormat:Text.PlainText;color:"#eee";font.pixelSize:18;font.weight:Font.Medium;Layout.fillWidth:true;wrapMode:Text.WordWrap;maximumLineCount:2;elide:Text.ElideRight }
       Caption { text:[media.selectedEntry.artist,media.selectedEntry.album,media.selectedEntry.genre].filter(Boolean).join(" · ");visible:!!text;Layout.fillWidth:true }
       Rectangle {
        Layout.fillWidth:true;Layout.preferredHeight:Math.min(210,width*.65);color:"#090909";radius:10;clip:true
        VideoOutput { id:video;objectName:"inlineVideoOutput";anchors.fill:parent;fillMode:VideoOutput.PreserveAspectFit }
        NativeIcon { anchors.centerIn:parent;width:40;height:40;name:media.currentTitle?"music":"play";tint:"#656565";visible:!player.hasVideo }
        Text { anchors.horizontalCenter:parent.horizontalCenter;anchors.bottom:parent.bottom;anchors.bottomMargin:12;width:parent.width*.9;text:library.subtitleText;textFormat:Text.PlainText;wrapMode:Text.WordWrap;horizontalAlignment:Text.AlignHCenter;color:"white";font.pixelSize:14;style:Text.Outline;styleColor:"black" }
       }
       Caption { visible:media.playbackError!=="";text:media.playbackError;Layout.fillWidth:true;color:"#d7b7a9" }
       Slider { Layout.fillWidth:true;visible:media.currentTitle!=="";from:0;to:Math.max(1,player.duration);value:player.position;enabled:player.seekable;onMoved:media.seekTo(value) }
       RowLayout {
        visible:media.currentTitle!=="";Layout.fillWidth:true
        Caption { text:media.timestamp(player.position) }
        Item { Layout.fillWidth:true }
        Caption { text:player.duration>0?media.timestamp(player.duration):"CANLI" }
       }
       RowLayout {
        Layout.fillWidth:true;spacing:6
        Action { iconName:"previous";hint:"Önceki";visible:media.currentTitle!=="";onClicked:library.advance(-1) }
        Action { text:media.selectedEntry.source==="catalog"?"İzleme seçenekleri":media.currentTitle===""?(["discovery","platform","platform_item"].indexOf(media.selectedEntry.source)>=0?"Platformda aç":"Oynat"):media.selectedEntry.id!==library.current.id?"Seçileni oynat":"";iconName:(media.selectedEntry.source!=="catalog" && media.selectedEntry.source!=="platform_item") && player.playbackState===MediaPlayer.PlayingState?"pause":"play";prominent:media.selectedEntry.source==="platform_item";hint:media.selectedEntry.source==="catalog"?"İzleme seçenekleri":player.playing?"Duraklat":"Oynat";Layout.fillWidth:true;onClicked:media.currentTitle==="" || (media.selectedEntry.id && media.selectedEntry.id!==library.current.id)?library.playId(media.selectedEntry.id):player.playing?player.pause():player.play() }
        Action { iconName:"next";hint:"Sonraki";visible:media.currentTitle!=="";onClicked:library.advance(1) }
        Action { iconName:"stop";hint:"Durdur";visible:media.currentTitle!=="";onClicked:media.stopPlayback() }
       }
       ColumnLayout {
        visible:(media.selectedEntry.launchOptions || []).length>0 && media.selectedEntry.source==="catalog"
        Layout.fillWidth:true;spacing:6
        Caption { text:"PLATFORMLARDA AÇ";font.pixelSize:9;font.letterSpacing:1.1;Layout.topMargin:2 }
        Repeater {
         model:media.selectedEntry.launchOptions || []
         delegate:Action {
          required property var modelData
          required property int index
          text:modelData.label;iconName:"play";prominent:index===0 && modelData.connected
          Layout.fillWidth:true
          onClicked:media.openService(modelData.url,modelData.name,modelData.platformId)
         }
        }
       }
       Action {
        visible:media.selectedEntry.source==="platform_item"
        text:"Ortak Kütüphaneden Kaldır";iconName:"close";Layout.fillWidth:true
        onClicked:{const rid=media.selectedEntry.id;if(library.removePlatformEntry(rid))media.selectedEntry=({});}
       }
       RowLayout {
        visible:media.currentTitle!=="";Layout.fillWidth:true
        Action { iconName:"volume";hint:speaker.muted?"Sesi aç":"Sessize al";onClicked:speaker.muted=!speaker.muted }
        Slider { Layout.fillWidth:true;from:0;to:1;value:speaker.volume;onMoved:speaker.volume=value }
        Action { iconName:"fullscreen";hint:"Tam ekran";onClicked:fullVideo.showFullScreen() }
       }
       RowLayout {
        visible:media.currentTitle!=="";Layout.fillWidth:true
        CheckBox { text:"Karıştır";checked:library.shuffle;onClicked:library.shuffle=checked;font.pixelSize:12 }
        Action { text:"Altyazı";onClicked:subtitleFile.open() }
       }
       Rectangle { Layout.fillWidth:true;implicitHeight:1;color:"#2a2a2a" }
       Action { visible:!!media.selectedEntry.id;text:media.selectedEntry.favorite?"Favorilerde":"Favorilere ekle";iconName:"heart";Layout.fillWidth:true;onClicked:library.toggleFavorite(media.selectedEntry.id) }
       ComboBox { visible:!!media.selectedEntry.id;Layout.fillWidth:true;model:["Listeye ekle"].concat(library.playlistNames);onActivated:if(currentIndex>0)library.addToPlaylist(currentText,media.selectedEntry.id);font.pixelSize:12 }
       Caption { visible:media.selectedEntry.source==="catalog";Layout.fillWidth:true;text:media.selectedEntry.providerStatus==="checked"?(media.selectedEntry.providers.length?"Türkiye · "+media.selectedEntry.providers.map(function(p){return p.name;}).join(" · "):"Türkiye’de abonelikle izleme kaynağı bulunamadı."):"İzleme kaynakları henüz doğrulanmadı." }
       Caption { visible:media.selectedEntry.source==="catalog";Layout.fillWidth:true;text:"Eser verisi: TMDB · İzleme kaynakları: JustWatch. İzleme seçenekleri servis bağlantılarını gösterir.";font.pixelSize:10 }
       Caption { text:media.selectedEntry.summary || "";visible:!!text;Layout.fillWidth:true;font.pixelSize:12 }
      }
     }
    }
   }
   RowLayout {
    Layout.fillWidth:true;spacing:8
    Rectangle { width:5;height:5;radius:2.5;color:library.busy?"#d1c4a3":"#737e76" }
    Caption { text:library.category==="catalog"?library.catalogStatus:library.status;Layout.fillWidth:true;font.pixelSize:11;color:"#7c7c7c" }
    Caption { text:"Island Media";font.pixelSize:10;color:"#626262" }
   }
  }
 }
 Loader {
  id:platformLoader;objectName:"platformLoader";anchors.fill:parent;active:false
  onLoaded:item.closed.connect(function(){platformLoader.active=false;platformLoader.source="";if(library.category==="jellyfin")library.probeJellyfin();})
 }
 Rectangle {
  anchors.fill:parent;color:"#151515";visible:platformLoader.active && platformLoader.status===Loader.Error
  Column { anchors.centerIn:parent;spacing:18
   Caption { text:"Platform görüntüsü açılamadı. Kütüphanen kullanılabilir." }
   Action { text:"Kütüphaneye dön";onClicked:platformLoader.active=false }
  }
 }
 Shortcut { sequence:"Ctrl+K";onActivated:searchField.forceActiveFocus() }
}
