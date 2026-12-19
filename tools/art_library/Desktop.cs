// Native lifetime for the local gallery. No external browser, listener or tray app left on exit.
using System;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class LibraryWindow : Form
{
    private readonly Uri home;
    private readonly string capture;
    private readonly WebView2 view;

    private LibraryWindow(string[] args)
    {
        home = new Uri(args[0]);
        if (home.Scheme != "http" || home.Host != "127.0.0.1" || home.AbsolutePath != "/")
            throw new ArgumentException("Invalid Art Library address.");
        Text = "Art Library";
        BackColor = Color.FromArgb(25, 25, 25);
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        MinimumSize = new Size(800, 540);
        var screen = Screen.PrimaryScreen.WorkingArea;
        ClientSize = new Size(Math.Min(1440, screen.Width - 48), Math.Min(884, screen.Height - 92));
        StartPosition = FormStartPosition.CenterScreen;
        if (args.Length > 2)
        {
            capture = args[2];
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            Location = new Point(-30000, -30000);
            ClientSize = new Size(1280, 720);
            Opacity = 0;
        }
        view = new WebView2 {
            Dock = DockStyle.Fill,
            DefaultBackgroundColor = BackColor,
            CreationProperties = new CoreWebView2CreationProperties {
                UserDataFolder = args[1],
                IsInPrivateModeEnabled = true
            }
        };
        Controls.Add(view);
    }

    protected override bool ShowWithoutActivation { get { return capture != null; } }

    protected override async void OnShown(EventArgs e)
    {
        base.OnShown(e);
        try
        {
            await view.EnsureCoreWebView2Async();
            if (IsDisposed) return;
            var core = view.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.Settings.IsSwipeNavigationEnabled = false;
            core.NavigationStarting += (sender, a) => {
                Uri target;
                a.Cancel = !Uri.TryCreate(a.Uri, UriKind.Absolute, out target) ||
                    target.GetLeftPart(UriPartial.Path) != home.GetLeftPart(UriPartial.Path);
            };
            core.NewWindowRequested += (sender, a) => a.Handled = true;
            core.PermissionRequested += (sender, a) => a.State = CoreWebView2PermissionState.Deny;
            core.DownloadStarting += (sender, a) => a.Cancel = true;
            core.Navigate(home.AbsoluteUri);
            if (capture == null) return;
            for (int i = 0; i < 120; ++i)
            {
                await Task.Delay(250);
                if (await core.ExecuteScriptAsync(
                    "!!document.querySelector('#creators button') && (document.querySelector('#placeholder').hidden || !!document.querySelector('#actionDialog[open], #results .empty:not([hidden])'))") == "true")
                {
                    await Task.Delay(1800);
                    using (var output = File.Create(capture))
                        await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, output);
                    Close();
                    return;
                }
            }
            throw new TimeoutException("Art Library did not finish loading.");
        }
        catch (Exception ex)
        {
            if (IsDisposed) return;
            Environment.ExitCode = 1;
            if (capture != null) File.WriteAllText(capture + ".error", ex.ToString());
            else MessageBox.Show(this, "Could not open Art Library. Check the Microsoft Edge WebView2 Runtime.\n\n" +
                                 ex.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
            Close();
        }
    }

    [STAThread]
    private static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        if (args.Length == 2 && (args[0] == "--tray" || args[0] == "--check-tray"))
        {
            LibraryTray.Run(args[0] == "--check-tray", args[1]);
            return;
        }
        using (var window = new LibraryWindow(args))
            Application.Run(window);
    }
}
