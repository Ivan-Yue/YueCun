using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
class Launcher {
    [STAThread]
    static void Main() {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        try {
            var launch = new ProcessStartInfo(Path.Combine(root, @"runtime\pythonw.exe"), "-B app.py");
            launch.WorkingDirectory = Path.Combine(root, "app");
            launch.UseShellExecute = false;
            using (var p = Process.Start(launch)) {
                p.WaitForExit();
                if (p.ExitCode != 0) MessageBox.Show("阅存启动或运行失败。请检查解压是否完整，以及 WebView2 和 VC++ x64 运行库。", "阅存");
            }
        } catch(Exception e) {
            MessageBox.Show("请先完整解压阅存文件夹。\n" + e.Message, "阅存");
        }
    }
}
