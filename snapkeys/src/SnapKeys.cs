// Syed Ishaq B. | ishaqzafar.com
//
// SnapKeys: macOS-style global screenshot hotkeys for Windows.
//   Left Alt + Left Shift + 3   full screen
//   Left Alt + Left Shift + 4   drag a selection (Space moves it, Esc or right-click cancels)
// Images are saved as PNG in Pictures\Screenshots.
//
// Written in C# 5 so the compiler that ships with Windows can build it (see build.cmd).

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("SnapKeys")]
[assembly: AssemblyProduct("SnapKeys")]
[assembly: AssemblyDescription("Global screenshot hotkeys")]
[assembly: AssemblyVersion("1.0.0.0")]

namespace SnapKeys
{
    internal static class Program
    {
        [STAThread]
        private static void Main()
        {
            bool isFirstInstance;
            using (new Mutex(true, @"Local\SnapKeys.SingleInstance", out isFirstInstance))
            {
                if (!isFirstInstance)
                {
                    MessageBox.Show("SnapKeys is already running. Look for its icon in the system tray.", "SnapKeys");
                    return;
                }

                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new TrayApp());
            }
        }
    }

    internal enum MonitorMode
    {
        OneFilePerMonitor = 0,
        AllInOneImage = 1,
        MonitorUnderCursor = 2
    }

    // Tray icon, menu, and the two capture commands.
    internal sealed class TrayApp : ApplicationContext
    {
        private const int HotkeyFullScreen = 1;
        private const int HotkeySelection = 2;

        private readonly NotifyIcon tray;
        private readonly HotkeyWindow hotkeys;
        private SelectionOverlay overlay;
        private FlashWindow flash;

        public TrayApp()
        {
            bool firstRun = Settings.IsFirstRun;
            Settings.RefreshStartupPath();

            tray = new NotifyIcon();
            tray.Icon = CreateTrayIcon();
            tray.Text = "SnapKeys: Left Alt + Left Shift + 3 or 4";
            tray.ContextMenuStrip = BuildMenu();
            tray.DoubleClick += delegate { OpenFolder(); };
            tray.Visible = true;

            hotkeys = new HotkeyWindow();
            hotkeys.Pressed += OnHotkey;

            List<string> unavailable = new List<string>();
            if (!hotkeys.Register(HotkeyFullScreen, Keys.D3)) unavailable.Add("Alt + Shift + 3");
            if (!hotkeys.Register(HotkeySelection, Keys.D4)) unavailable.Add("Alt + Shift + 4");

            if (unavailable.Count > 0)
            {
                ShowError("Another program already uses " + string.Join(" and ", unavailable.ToArray()) +
                          ". Close that program or change its shortcut, then restart SnapKeys.");
            }
            else if (firstRun)
            {
                Settings.MarkFirstRunDone();
                tray.ShowBalloonTip(5000, "SnapKeys is running",
                    "Right-click the tray icon to start it with Windows.", ToolTipIcon.Info);
            }
        }

        private void OnHotkey(int id)
        {
            if (overlay != null) return;

            try
            {
                HideFlash();
                if (id == HotkeyFullScreen) CaptureFullScreen();
                else if (id == HotkeySelection) StartSelection();
            }
            catch (Exception ex)
            {
                ShowCaptureError(ex);
            }
        }

        private void CaptureFullScreen()
        {
            DateTime takenAt = DateTime.Now;
            Rectangle desktop = Native.VirtualScreen();

            using (Bitmap shot = ScreenGrabber.Grab(desktop))
            {
                List<Rectangle> areas = new List<Rectangle>();
                if (Settings.MonitorMode == MonitorMode.AllInOneImage)
                {
                    areas.Add(desktop);
                }
                else if (Settings.MonitorMode == MonitorMode.MonitorUnderCursor)
                {
                    areas.Add(Screen.FromPoint(Cursor.Position).Bounds);
                }
                else
                {
                    // Primary first, so it gets the plain filename.
                    areas.Add(Screen.PrimaryScreen.Bounds);
                    foreach (Screen screen in Screen.AllScreens)
                    {
                        if (!areas.Contains(screen.Bounds)) areas.Add(screen.Bounds);
                    }
                }

                foreach (Rectangle area in areas)
                {
                    Rectangle local = area;
                    local.Offset(-desktop.X, -desktop.Y);
                    using (Bitmap part = ScreenGrabber.Crop(shot, local)) ScreenGrabber.Save(part, takenAt);
                }

                if (Settings.CopyToClipboard)
                {
                    Rectangle first = areas[0];
                    first.Offset(-desktop.X, -desktop.Y);
                    using (Bitmap part = ScreenGrabber.Crop(shot, first)) Clipboard.SetImage(part);
                }
            }

            ShowFlash(desktop);
        }

        private void StartSelection()
        {
            DateTime takenAt = DateTime.Now;
            Rectangle desktop = Native.VirtualScreen();

            // The screen is captured before the overlay opens, so menus and tooltips stay in the shot.
            Bitmap shot = ScreenGrabber.Grab(desktop);
            try
            {
                overlay = new SelectionOverlay(shot, desktop);
            }
            catch
            {
                shot.Dispose();
                throw;
            }

            overlay.FormClosed += delegate
            {
                Rectangle selection = overlay.Result;
                overlay = null;
                try
                {
                    if (!selection.IsEmpty)
                    {
                        using (Bitmap part = ScreenGrabber.Crop(shot, selection))
                        {
                            ScreenGrabber.Save(part, takenAt);
                            if (Settings.CopyToClipboard) Clipboard.SetImage(part);
                        }
                        selection.Offset(desktop.Location);
                        ShowFlash(selection);
                    }
                }
                catch (Exception ex)
                {
                    ShowCaptureError(ex);
                }
                finally
                {
                    shot.Dispose();
                }
            };
            overlay.Show();
            overlay.CoverDesktop();
        }

        private void ShowFlash(Rectangle area)
        {
            flash = new FlashWindow(area);
            flash.Show();
        }

        // Keeps the flash from one capture out of the next one.
        private void HideFlash()
        {
            if (flash == null) return;
            if (!flash.IsDisposed)
            {
                flash.Close();
                Native.WaitForCompositor();
            }
            flash = null;
        }

        private ContextMenuStrip BuildMenu()
        {
            ContextMenuStrip menu = new ContextMenuStrip();

            ToolStripMenuItem full = new ToolStripMenuItem("Full screen");
            full.ShortcutKeyDisplayString = "Left Alt+Left Shift+3";
            full.Enabled = false;
            ToolStripMenuItem select = new ToolStripMenuItem("Selection");
            select.ShortcutKeyDisplayString = "Left Alt+Left Shift+4";
            select.Enabled = false;

            ToolStripMenuItem open = new ToolStripMenuItem("Open Screenshots folder");
            open.Click += delegate { OpenFolder(); };

            ToolStripMenuItem monitors = new ToolStripMenuItem("Full screen with several monitors");
            AddMonitorChoice(monitors, "One file per monitor", MonitorMode.OneFilePerMonitor);
            AddMonitorChoice(monitors, "All monitors in one image", MonitorMode.AllInOneImage);
            AddMonitorChoice(monitors, "Only the monitor with the pointer", MonitorMode.MonitorUnderCursor);

            ToolStripMenuItem copy = new ToolStripMenuItem("Also copy to clipboard");
            copy.Click += delegate { Settings.CopyToClipboard = !Settings.CopyToClipboard; };

            ToolStripMenuItem startup = new ToolStripMenuItem("Start with Windows");
            startup.Click += delegate { Settings.StartWithWindows = !Settings.StartWithWindows; };

            ToolStripMenuItem exit = new ToolStripMenuItem("Exit");
            exit.Click += delegate { ExitThread(); };

            menu.Items.AddRange(new ToolStripItem[]
            {
                full, select, new ToolStripSeparator(),
                open, new ToolStripSeparator(),
                monitors, copy, startup, new ToolStripSeparator(),
                exit
            });

            menu.Opening += delegate
            {
                copy.Checked = Settings.CopyToClipboard;
                startup.Checked = Settings.StartWithWindows;
                foreach (ToolStripMenuItem item in monitors.DropDownItems)
                {
                    item.Checked = (MonitorMode)item.Tag == Settings.MonitorMode;
                }
            };
            return menu;
        }

        private static void AddMonitorChoice(ToolStripMenuItem parent, string text, MonitorMode mode)
        {
            ToolStripMenuItem item = new ToolStripMenuItem(text);
            item.Tag = mode;
            item.Click += delegate { Settings.MonitorMode = mode; };
            parent.DropDownItems.Add(item);
        }

        private void OpenFolder()
        {
            try
            {
                Process.Start("explorer.exe", "\"" + ScreenGrabber.EnsureFolder() + "\"");
            }
            catch (Exception ex)
            {
                ShowError("Could not open the Screenshots folder. " + ex.Message);
            }
        }

        private static void ShowCaptureError(Exception ex)
        {
            ShowError("The screenshot could not be completed. " + ex.Message);
        }

        private static void ShowError(string message)
        {
            // A message box, because Do Not Disturb hides tray notifications.
            MessageBox.Show(message, "SnapKeys", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }

        private static Icon CreateTrayIcon()
        {
            using (Bitmap bitmap = new Bitmap(32, 32, PixelFormat.Format32bppArgb))
            {
                using (Graphics g = Graphics.FromImage(bitmap))
                using (Brush body = new SolidBrush(Color.FromArgb(0, 120, 212)))
                using (Pen lens = new Pen(Color.White, 3f))
                {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    g.FillRectangle(body, 10, 4, 12, 6);
                    g.FillRectangle(body, 1, 8, 30, 20);
                    g.DrawEllipse(lens, 10, 12, 12, 12);
                }
                return Icon.FromHandle(bitmap.GetHicon());
            }
        }

        protected override void ExitThreadCore()
        {
            hotkeys.Dispose();
            tray.Visible = false;
            tray.Dispose();
            base.ExitThreadCore();
        }
    }

    // Invisible window that owns the system-wide hotkeys.
    internal sealed class HotkeyWindow : NativeWindow, IDisposable
    {
        private readonly List<int> registered = new List<int>();

        public event Action<int> Pressed;

        public HotkeyWindow()
        {
            CreateHandle(new CreateParams());
        }

        public bool Register(int id, Keys key)
        {
            uint modifiers = Native.MOD_ALT | Native.MOD_SHIFT | Native.MOD_NOREPEAT;
            if (!Native.RegisterHotKey(Handle, id, modifiers, (uint)key)) return false;
            registered.Add(id);
            return true;
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == Native.WM_HOTKEY)
            {
                // Windows cannot register left-only modifiers, so right-hand presses are filtered here.
                if (!UsesRightHandKey(Keys.LMenu, Keys.RMenu) && !UsesRightHandKey(Keys.LShiftKey, Keys.RShiftKey))
                {
                    // An unassigned key press stops the Alt release from opening the active app's menu bar.
                    Native.TapUnassignedKey();
                    if (Pressed != null) Pressed(m.WParam.ToInt32());
                }
                return;
            }
            base.WndProc(ref m);
        }

        private static bool UsesRightHandKey(Keys left, Keys right)
        {
            return Native.IsKeyDown(right) && !Native.IsKeyDown(left);
        }

        public void Dispose()
        {
            foreach (int id in registered) Native.UnregisterHotKey(Handle, id);
            registered.Clear();
            DestroyHandle();
        }
    }

    // Shows the frozen desktop, dimmed, and lets the user drag a rectangle on it.
    internal sealed class SelectionOverlay : Form
    {
        private const int SmallestSide = 3;

        private readonly Bitmap shot;
        private readonly Bitmap dimmed;
        private readonly Rectangle desktop;
        private readonly Font labelFont = new Font("Segoe UI", 9f);
        private bool dragging;
        private Point anchor;
        private Point current;
        private Rectangle painted;

        // Selected area in bitmap coordinates. Empty when cancelled.
        public Rectangle Result { get; private set; }

        public SelectionOverlay(Bitmap shot, Rectangle desktop)
        {
            this.shot = shot;
            this.desktop = desktop;
            dimmed = CreateDimmedCopy(shot);

            Text = "SnapKeys selection";
            AutoScaleMode = AutoScaleMode.None;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = false;
            TopMost = true;
            Cursor = Cursors.Cross;
            Bounds = desktop;
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint |
                     ControlStyles.OptimizedDoubleBuffer | ControlStyles.Opaque, true);
        }

        // Sets the size in physical pixels and takes keyboard focus so Esc works.
        public void CoverDesktop()
        {
            Native.SetWindowPos(Handle, Native.HWND_TOPMOST, desktop.X, desktop.Y,
                desktop.Width, desktop.Height, Native.SWP_SHOWWINDOW);
            Native.SetForegroundWindow(Handle);
            Activate();
        }

        private Rectangle Selection
        {
            get
            {
                if (!dragging) return Rectangle.Empty;
                Rectangle r = Rectangle.FromLTRB(
                    Math.Min(anchor.X, current.X), Math.Min(anchor.Y, current.Y),
                    Math.Max(anchor.X, current.X) + 1, Math.Max(anchor.Y, current.Y) + 1);
                return Rectangle.Intersect(r, new Rectangle(Point.Empty, shot.Size));
            }
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button == MouseButtons.Left)
            {
                dragging = true;
                anchor = current = e.Location;
                Redraw();
            }
            else if (e.Button == MouseButtons.Right)
            {
                Close();
            }
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            if (!dragging) return;

            if (Native.IsKeyDown(Keys.Space))
            {
                anchor.Offset(e.X - current.X, e.Y - current.Y);
            }
            current = e.Location;
            Redraw();
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            if (e.Button != MouseButtons.Left || !dragging) return;

            Rectangle selection = Selection;
            if (selection.Width >= SmallestSide && selection.Height >= SmallestSide) Result = selection;
            Close();
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            base.OnKeyDown(e);
            if (e.KeyCode == Keys.Escape) Close();
        }

        private void Redraw()
        {
            Rectangle area = Selection;
            area.Inflate(2, 2);
            area = Rectangle.Union(area, LabelArea(Selection));
            Invalidate(painted.IsEmpty ? area : Rectangle.Union(painted, area));
            painted = area;
        }

        private static string LabelText(Rectangle selection)
        {
            return selection.Width + " x " + selection.Height;
        }

        private Rectangle LabelArea(Rectangle selection)
        {
            Size size = TextRenderer.MeasureText(LabelText(selection), labelFont);
            size.Width += 8;
            size.Height += 4;
            int x = Math.Min(current.X + 14, shot.Width - size.Width);
            int y = Math.Min(current.Y + 14, shot.Height - size.Height);
            return new Rectangle(new Point(Math.Max(0, x), Math.Max(0, y)), size);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            Rectangle clip = e.ClipRectangle;
            g.CompositingMode = CompositingMode.SourceCopy;
            g.InterpolationMode = InterpolationMode.NearestNeighbor;
            g.PixelOffsetMode = PixelOffsetMode.Half;
            g.DrawImage(dimmed, clip, clip, GraphicsUnit.Pixel);

            Rectangle selection = Selection;
            if (selection.IsEmpty) return;

            Rectangle visible = Rectangle.Intersect(selection, clip);
            if (!visible.IsEmpty) g.DrawImage(shot, visible, visible, GraphicsUnit.Pixel);

            g.CompositingMode = CompositingMode.SourceOver;
            g.PixelOffsetMode = PixelOffsetMode.Default;
            g.DrawRectangle(Pens.White, selection.X - 1, selection.Y - 1, selection.Width + 1, selection.Height + 1);

            Rectangle label = LabelArea(selection);
            g.FillRectangle(Brushes.Black, label);
            TextRenderer.DrawText(g, LabelText(selection), labelFont, label, Color.White,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
        }

        private static Bitmap CreateDimmedCopy(Bitmap source)
        {
            Rectangle all = new Rectangle(Point.Empty, source.Size);
            Bitmap copy = new Bitmap(source.Width, source.Height, PixelFormat.Format32bppPArgb);
            using (Graphics g = Graphics.FromImage(copy))
            using (Brush shade = new SolidBrush(Color.FromArgb(90, 0, 0, 0)))
            {
                g.DrawImage(source, all, all, GraphicsUnit.Pixel);
                g.FillRectangle(shade, all);
            }
            return copy;
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                dimmed.Dispose();
                labelFont.Dispose();
            }
            base.Dispose(disposing);
        }
    }

    // Brief white flash that confirms a capture. Never takes focus or clicks.
    internal sealed class FlashWindow : Form
    {
        private readonly Rectangle area;
        private readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();

        public FlashWindow(Rectangle area)
        {
            this.area = area;
            AutoScaleMode = AutoScaleMode.None;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = false;
            BackColor = Color.White;
            Opacity = 0.35;
            Bounds = area;
            timer.Interval = 120;
            timer.Tick += delegate { Close(); };
        }

        protected override bool ShowWithoutActivation
        {
            get { return true; }
        }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams cp = base.CreateParams;
                cp.ExStyle |= Native.WS_EX_TOPMOST | Native.WS_EX_TRANSPARENT |
                              Native.WS_EX_TOOLWINDOW | Native.WS_EX_NOACTIVATE;
                return cp;
            }
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            Native.SetWindowPos(Handle, Native.HWND_TOPMOST, area.X, area.Y, area.Width, area.Height,
                Native.SWP_NOACTIVATE);
            timer.Start();
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing) timer.Dispose();
            base.Dispose(disposing);
        }
    }

    internal static class ScreenGrabber
    {
        public static Bitmap Grab(Rectangle area)
        {
            Bitmap bitmap = new Bitmap(area.Width, area.Height, PixelFormat.Format32bppRgb);
            try
            {
                using (Graphics g = Graphics.FromImage(bitmap))
                {
                    g.CopyFromScreen(area.Location, Point.Empty, area.Size, CopyPixelOperation.SourceCopy);
                }
                return bitmap;
            }
            catch
            {
                bitmap.Dispose();
                throw;
            }
        }

        public static Bitmap Crop(Bitmap source, Rectangle area)
        {
            area.Intersect(new Rectangle(Point.Empty, source.Size));
            return source.Clone(area, PixelFormat.Format24bppRgb);
        }

        public static string EnsureFolder()
        {
            string pictures = Environment.GetFolderPath(Environment.SpecialFolder.MyPictures);
            if (string.IsNullOrEmpty(pictures)) throw new IOException("Windows did not report a Pictures folder.");
            string folder = Path.Combine(pictures, "Screenshots");
            Directory.CreateDirectory(folder);
            return folder;
        }

        // Never overwrites: a second file in the same second becomes "... (2).png".
        public static string Save(Bitmap image, DateTime takenAt)
        {
            string name = takenAt.ToString("yyyy-MM-dd HH-mm-ss", CultureInfo.InvariantCulture);
            string folder = EnsureFolder();

            for (int n = 1; ; n++)
            {
                string path = Path.Combine(folder, n == 1 ? name + ".png" : name + " (" + n + ").png");
                if (File.Exists(path)) continue;
                using (FileStream file = new FileStream(path, FileMode.CreateNew, FileAccess.ReadWrite))
                {
                    image.Save(file, ImageFormat.Png);
                }
                return path;
            }
        }
    }

    // Per-user settings. No administrator rights needed.
    internal static class Settings
    {
        private const string AppKey = @"HKEY_CURRENT_USER\Software\SnapKeys";
        private const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
        private const string RunValue = "SnapKeys";

        public static bool IsFirstRun
        {
            get { return Read("FirstRunDone", 0) == 0; }
        }

        public static void MarkFirstRunDone()
        {
            Write("FirstRunDone", 1);
        }

        public static bool CopyToClipboard
        {
            get { return Read("CopyToClipboard", 0) != 0; }
            set { Write("CopyToClipboard", value ? 1 : 0); }
        }

        public static MonitorMode MonitorMode
        {
            get { return (MonitorMode)Read("MonitorMode", (int)MonitorMode.OneFilePerMonitor); }
            set { Write("MonitorMode", (int)value); }
        }

        public static bool StartWithWindows
        {
            get
            {
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey(RunKey))
                {
                    return key != null && key.GetValue(RunValue) != null;
                }
            }
            set
            {
                using (RegistryKey key = Registry.CurrentUser.CreateSubKey(RunKey))
                {
                    if (value) key.SetValue(RunValue, "\"" + Application.ExecutablePath + "\"");
                    else key.DeleteValue(RunValue, false);
                }
            }
        }

        // Keeps the startup entry correct after the .exe has been moved.
        public static void RefreshStartupPath()
        {
            if (StartWithWindows) StartWithWindows = true;
        }

        private static int Read(string name, int fallback)
        {
            object value = Registry.GetValue(AppKey, name, fallback);
            return value is int ? (int)value : fallback;
        }

        private static void Write(string name, int value)
        {
            Registry.SetValue(AppKey, name, value, RegistryValueKind.DWord);
        }
    }

    internal static class Native
    {
        // sig:U3llZCBJc2hhcSBCLiB8IGlzaGFxemFmYXIuY29t
        public const int WM_HOTKEY = 0x0312;
        public const uint MOD_ALT = 0x0001;
        public const uint MOD_SHIFT = 0x0004;
        public const uint MOD_NOREPEAT = 0x4000;
        public const int WS_EX_TOPMOST = 0x00000008;
        public const int WS_EX_TRANSPARENT = 0x00000020;
        public const int WS_EX_TOOLWINDOW = 0x00000080;
        public const int WS_EX_NOACTIVATE = 0x08000000;
        public const uint SWP_NOACTIVATE = 0x0010;
        public const uint SWP_SHOWWINDOW = 0x0040;
        public static readonly IntPtr HWND_TOPMOST = new IntPtr(-1);

        private const byte VK_UNASSIGNED = 0xE8;
        private const uint KEYEVENTF_KEYUP = 0x0002;

        [DllImport("user32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        public static extern bool RegisterHotKey(IntPtr window, int id, uint modifiers, uint key);

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        public static extern bool UnregisterHotKey(IntPtr window, int id);

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        public static extern bool SetForegroundWindow(IntPtr window);

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        public static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint flags);

        [DllImport("user32.dll")]
        private static extern short GetAsyncKeyState(int key);

        [DllImport("user32.dll")]
        private static extern int GetSystemMetrics(int index);

        [DllImport("user32.dll")]
        private static extern void keybd_event(byte key, byte scan, uint flags, UIntPtr extra);

        [DllImport("dwmapi.dll")]
        private static extern int DwmFlush();

        public static bool IsKeyDown(Keys key)
        {
            return (GetAsyncKeyState((int)key) & 0x8000) != 0;
        }

        public static void TapUnassignedKey()
        {
            keybd_event(VK_UNASSIGNED, 0, 0, UIntPtr.Zero);
            keybd_event(VK_UNASSIGNED, 0, KEYEVENTF_KEYUP, UIntPtr.Zero);
        }

        public static void WaitForCompositor()
        {
            DwmFlush();
        }

        // Bounding box of all monitors in physical pixels.
        public static Rectangle VirtualScreen()
        {
            return new Rectangle(GetSystemMetrics(76), GetSystemMetrics(77), GetSystemMetrics(78), GetSystemMetrics(79));
        }
    }
}
