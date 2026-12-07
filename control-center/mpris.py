"""Standard desktop media controls for the island, using only the session bus."""
import time
import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
from PySide6.QtCore import QTimer
PLAYER='org.mpris.MediaPlayer2.Player';ROOT='org.mpris.MediaPlayer2';PROPS='org.freedesktop.DBus.Properties'
class Mpris(dbus.service.Object):
    def __init__(self,library,raise_window,quit_app,name='org.mpris.MediaPlayer2.efonIsland'):
        self.library=library;self.raise_window=raise_window;self.quit_app=quit_app;self.position=0;self.duration=0;self.status='Stopped';self.volume=.7;self.sample=time.monotonic();self.metadata=dbus.Dictionary({},signature='sv')
        bus=dbus.SessionBus(mainloop=DBusGMainLoop());self.name=dbus.service.BusName(name,bus=bus,do_not_queue=True)
        super().__init__(self.name,'/org/mpris/MediaPlayer2')
        self.timer=QTimer(library);self.timer.setInterval(80)
        self.timer.timeout.connect(self.pump);self.timer.start()
    def pump(self):
        context=GLib.MainContext.default()
        for _ in range(8):
            if not context.pending():break
            context.iteration(False)
    def update(self,position,duration,state,volume):
        item=self.library.entry(self.library._native_current) or {};status={'playing':'Playing','paused':'Paused'}.get(state,'Stopped')
        meta=dbus.Dictionary({'mpris:trackid':dbus.ObjectPath('/org/mpris/MediaPlayer2/track/'+str(item.get('id','none')).replace('-','_')),
              'mpris:length':dbus.Int64(max(0,int(duration*1000))),'xesam:title':item.get('name',''),
              'xesam:artist':dbus.Array([item.get('artist','')],signature='s'),'xesam:album':item.get('album',''),
              'xesam:artUrl':item.get('cover',''),'xesam:url':item.get('url','')},signature='sv')
        changes={}
        if status!=self.status:changes['PlaybackStatus']=status
        if meta!=self.metadata:changes['Metadata']=meta
        if abs(volume-self.volume)>.001:changes['Volume']=dbus.Double(volume)
        if abs(position-self.position)>2000:self.Seeked(dbus.Int64(max(0,int(position*1000))))
        self.position=position;self.duration=duration;self.status=status;self.volume=volume;self.metadata=meta;self.sample=time.monotonic()
        if changes:self.PropertiesChanged(PLAYER,changes,[])
    def properties(self,interface):
        if interface==ROOT:return {'CanQuit':True,'CanRaise':True,'HasTrackList':False,'Identity':'Island Media','DesktopEntry':'org.efon.MediaCenter','SupportedUriSchemes':dbus.Array(['file','http','https'],signature='s'),'SupportedMimeTypes':dbus.Array(['audio/mpeg','audio/flac','audio/ogg','audio/wav','video/mp4','video/webm','video/x-matroska'],signature='s')}
        if interface!=PLAYER:raise dbus.exceptions.DBusException('Unknown interface')
        position=self.position+((time.monotonic()-self.sample)*1000 if self.status=='Playing' else 0)
        return {'PlaybackStatus':self.status,'LoopStatus':'None','Rate':dbus.Double(1),'Shuffle':self.library.shuffle,'Metadata':self.metadata,'Volume':dbus.Double(self.volume),'Position':dbus.Int64(max(0,int(min(position,self.duration or position)*1000))),'MinimumRate':dbus.Double(1),'MaximumRate':dbus.Double(1),'CanGoNext':bool(self.library._queue),'CanGoPrevious':bool(self.library._queue),'CanPlay':bool(self.library.current),'CanPause':True,'CanSeek':self.duration>0,'CanControl':True}
    @dbus.service.method(PROPS,in_signature='ss',out_signature='v')
    def Get(self,interface,name):return self.properties(interface)[name]
    @dbus.service.method(PROPS,in_signature='s',out_signature='a{sv}')
    def GetAll(self,interface):return self.properties(interface)
    @dbus.service.method(PROPS,in_signature='ssv')
    def Set(self,interface,name,value):
        if interface==PLAYER and name=='Volume':self.library.controlRequested.emit('volume',max(0,min(1,float(value))))
        elif interface==PLAYER and name=='Shuffle':self.library.shuffle=bool(value)
    @dbus.service.signal(PROPS,signature='sa{sv}as')
    def PropertiesChanged(self,interface,changed,invalidated):pass
    @dbus.service.signal(PLAYER,signature='x')
    def Seeked(self,position):pass
    @dbus.service.method(ROOT)
    def Raise(self):self.raise_window()
    @dbus.service.method(ROOT)
    def Quit(self):self.quit_app()
    @dbus.service.method(PLAYER)
    def Play(self):
        if self.status=='Stopped' and self.library._native_current:self.library.playId(self.library._native_current)
        else:self.library.controlRequested.emit('play',0)
    @dbus.service.method(PLAYER)
    def Pause(self):self.library.controlRequested.emit('pause',0)
    @dbus.service.method(PLAYER)
    def PlayPause(self):
        if self.status=='Stopped':self.Play()
        else:self.library.controlRequested.emit('toggle',0)
    @dbus.service.method(PLAYER)
    def Stop(self):self.library.controlRequested.emit('stop',0)
    @dbus.service.method(PLAYER)
    def Next(self):self.library.advance(1)
    @dbus.service.method(PLAYER)
    def Previous(self):self.library.advance(-1)
    @dbus.service.method(PLAYER,in_signature='x')
    def Seek(self,offset):self.library.controlRequested.emit('seek',max(0,self.position+int(offset)/1000))
    @dbus.service.method(PLAYER,in_signature='ox')
    def SetPosition(self,track,position):
        if track==self.metadata.get('mpris:trackid'):self.library.controlRequested.emit('seek',max(0,int(position)/1000))
    @dbus.service.method(PLAYER,in_signature='s')
    def OpenUri(self,uri):
        item=next((x for x in self.library.all_entries() if x.get('url')==uri and x.get('source')!='discovery'),None)
        if item:self.library.playId(item['id'])
    def stop(self):self.timer.stop();self.remove_from_connection();self.name=None
