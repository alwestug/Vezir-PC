using System;
using System.Linq;
using System.Threading.Tasks;
using Windows.Media.Capture;
using Windows.Media.Capture.Frames;
using Windows.Graphics.Imaging;

public static class USBStream {
 public static void Main(){ Open().GetAwaiter().GetResult(); } public static async Task Open(){
  var a=MediaFrameSourceGroup.FindAllAsync(); while((int)a.Status==0)await Task.Delay(20);var groups=a.GetResults();
  var name=Environment.GetEnvironmentVariable("VEZIR_KAMERA");
  var g=groups.FirstOrDefault(x=>x.DisplayName==name);
  if(g==null)return;
  using(var c=new MediaCapture()){
   var init=c.InitializeAsync(new MediaCaptureInitializationSettings{
    SourceGroup=g,SharingMode=MediaCaptureSharingMode.SharedReadOnly,
    StreamingCaptureMode=StreamingCaptureMode.Video,MemoryPreference=MediaCaptureMemoryPreference.Cpu});while((int)init.Status==0)await Task.Delay(20);init.GetResults();
   var src=c.FrameSources.Values.First(s=>s.Info.SourceKind==MediaFrameSourceKind.Color);
   var b1=c.CreateFrameReaderAsync(src,"BGRA8");while((int)b1.Status==0)await Task.Delay(20);using(var r=b1.GetResults()){
    var op=r.StartAsync();while((int)op.Status==0)await Task.Delay(20);var status=op.GetResults();
    Console.Error.WriteLine(status);
    if(status!=MediaFrameReaderStartStatus.Success)return;
    var stream=Console.OpenStandardOutput();
    int misses=0;
    while(misses++<80){
     await Task.Delay(95);
     using(var f=r.TryAcquireLatestFrame()){
      if(f==null || f.VideoMediaFrame==null) continue;
      using(var b=f.VideoMediaFrame.SoftwareBitmap){
       if(b==null)continue;
       misses=0;
       byte[] data=new byte[b.PixelWidth*b.PixelHeight*4];
       var buf=new Windows.Storage.Streams.Buffer((uint)data.Length);b.CopyToBuffer(buf);using(var dr=Windows.Storage.Streams.DataReader.FromBuffer(buf)){ dr.ReadBytes(data); }
       var h=BitConverter.GetBytes(b.PixelWidth).Concat(BitConverter.GetBytes(b.PixelHeight)).ToArray();
       stream.Write(h,0,8);
       stream.Write(data,0,data.Length);
      }
     }
    }
    var end=r.StopAsync();while((int)end.Status==0)await Task.Delay(20);
   }
  }
 }
}



