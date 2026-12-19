// This helper has no network listener. Only its parent can read the menu commands.
using System;
using System.Drawing;
using System.Threading;
using System.Windows.Forms;

internal static class LibraryTray
{
    private static void Send(string command)
    {
        try { Console.WriteLine(command); Console.Out.Flush(); }
        catch (System.IO.IOException) { Application.ExitThread(); }
    }

    public static void Run(bool test, string version)
    {
        using (var icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath))
        using (var menu = new ContextMenuStrip())
        using (var tray = new NotifyIcon { Icon = icon, Text = "Art Library " + version, ContextMenuStrip = menu })
        {
            menu.Items.Add(tray.Text).Enabled = false;
            menu.Items.Add(new ToolStripSeparator());
            var open = menu.Items.Add("Open Art Library", null, (s, e) => Send("open"));
            var updates = menu.Items.Add("Check for updates…", null, (s, e) => Send("updates"));
            menu.Items.Add(new ToolStripSeparator());
            var quit = menu.Items.Add("Quit Art Library", null, (s, e) => Send("quit"));
            var force = menu.Items.Add("Force Quit…", null, (s, e) => {
                if (test || MessageBox.Show("Force quit Art Library? An unfinished import, copy or thumbnail may be lost.",
                    "Art Library", MessageBoxButtons.YesNo, MessageBoxIcon.Warning,
                    MessageBoxDefaultButton.Button2) == DialogResult.Yes) Send("force");
            });
            tray.MouseClick += (s, e) => { if (e.Button == MouseButtons.Left) Send("open"); };
            // The pipe closes even if the launcher crashes. Remove the icon on the UI thread.
            var ui = new WindowsFormsSynchronizationContext();
            var reader = new Thread(() => {
                try
                {
                    string line;
                    while ((line = Console.ReadLine()) != null)
                    {
                        if (line == "stop") break;
                        string command = line;
                        ui.Post(_ => {
                            if (test)
                            {
                                if (command == "open") open.PerformClick();
                                if (command == "updates") updates.PerformClick();
                                if (command == "quit") quit.PerformClick();
                                if (command == "force") force.PerformClick();
                            }
                            else if (command == "busy" || command == "updating")
                            {
                                tray.ShowBalloonTip(4000, "Art Library",
                                    command == "busy" ? "Work is still in progress. Try quitting again when it finishes."
                                                      : "Wait for the update to finish before quitting.",
                                    ToolTipIcon.Info);
                            }
                        }, null);
                    }
                }
                catch (System.IO.IOException) { }
                finally { ui.Post(_ => Application.ExitThread(), null); }
            });
            reader.IsBackground = true;
            tray.Visible = !test;
            reader.Start();
            Application.Run();
            tray.Visible = false;
            ui.Dispose();
        }
    }
}
