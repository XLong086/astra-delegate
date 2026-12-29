using System;
using System.Reflection;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Shapes;
using Screen = System.Windows.Forms.Screen;

[assembly: AssemblyTitle("雨铃 · Rainbell")]
[assembly: AssemblyProduct("Rainbell")]
[assembly: AssemblyDescription("Rainbell floating project panel for Windows")]
[assembly: AssemblyVersion("0.2.0.2")]
[assembly: AssemblyInformationalVersion("0.2.0-alpha.2")]

namespace Rainbell
{
    internal sealed class Island : Window
    {
        internal readonly Board State = new Board();
        internal readonly Border Surface = new Border();
        private static readonly Brush Ink = Tint("#F3F6F8"), Soft = Tint("#AAB4C0"),
            Mint = Tint("#91E7CB"), Night = Tint("#101417"), Card = Tint("#1C2227"),
            Quiet = Tint("#2C353D"), Pine = Tint("#20443D"), Amber = Tint("#FFCE84");

        private static Brush Tint(string value)
        {
            var b = (Brush)new BrushConverter().ConvertFromString(value);
            b.Freeze();
            return b;
        }

        private static TextBlock Label(string text, double size, Brush color, bool bold = false)
        {
            return new TextBlock {
                Text = text, FontSize = size, Foreground = color,
                FontWeight = bold ? FontWeights.SemiBold : FontWeights.Normal,
                VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis
            };
        }

        // The first item uses the free width. All other controls align to the right.
        private static Grid Line(double height, params FrameworkElement[] items)
        {
            var row = new Grid { Height = height };
            for (int i = 0; i < items.Length; i++)
            {
                row.ColumnDefinitions.Add(new ColumnDefinition {
                    Width = i == 0 ? new GridLength(1, GridUnitType.Star) : GridLength.Auto
                });
                if (i != 0) items[i].Margin = new Thickness(7, 0, 0, 0);
                Grid.SetColumn(items[i], i);
                row.Children.Add(items[i]);
            }
            return row;
        }

        private static StackPanel Inline(params FrameworkElement[] items)
        {
            var group = new StackPanel { Orientation = Orientation.Horizontal };
            foreach (var item in items) group.Children.Add(item);
            return group;
        }

        private static ControlTemplate ButtonShape()
        {
            var border = new FrameworkElementFactory(typeof(Border));
            border.SetValue(Border.CornerRadiusProperty, new CornerRadius(10));
            border.SetValue(Border.BackgroundProperty, new TemplateBindingExtension(BackgroundProperty));
            border.SetValue(Border.BorderThicknessProperty, new Thickness(1));
            border.SetValue(Border.BorderBrushProperty, new TemplateBindingExtension(BorderBrushProperty));
            var content = new FrameworkElementFactory(typeof(ContentPresenter));
            content.SetValue(VerticalAlignmentProperty, VerticalAlignment.Center);
            content.SetValue(HorizontalAlignmentProperty, HorizontalAlignment.Center);
            border.AppendChild(content);
            var template = new ControlTemplate(typeof(Button)) { VisualTree = border };
            Trigger focus = new Trigger { Property = IsKeyboardFocusedProperty, Value = true };
            focus.Setters.Add(new Setter(BorderBrushProperty, Brushes.White));
            template.Triggers.Add(focus);
            Trigger hover = new Trigger { Property = IsMouseOverProperty, Value = true };
            hover.Setters.Add(new Setter(BorderBrushProperty, Mint));
            template.Triggers.Add(hover);
            Trigger pressed = new Trigger { Property = Button.IsPressedProperty, Value = true };
            pressed.Setters.Add(new Setter(OpacityProperty, .74));
            template.Triggers.Add(pressed);
            return template;
        }

        private readonly ControlTemplate shape = ButtonShape();
        private Button KeyButton(string name, string title, int width, Action change,
            Brush background = null, Brush color = null, int height = 30)
        {
            var button = new Button {
                Name = name, Content = title, Template = shape, Cursor = Cursors.Hand,
                Width = width, Height = height, Background = background ?? Quiet,
                Foreground = color ?? Ink, FontSize = 13, FontWeight = FontWeights.Medium,
                BorderBrush = Brushes.Transparent, FocusVisualStyle = null
            };
            AutomationProperties.SetName(button, name == "Quit" ? "退出雨铃" : title);
            button.Click += delegate {
                if (!button.IsEnabled) return;
                State.Feedback = "";
                change();
                if (name != "Quit") Draw(button.IsKeyboardFocused ? name : null);
            };
            return button;
        }

        private static Border Mark()
        {
            var glyph = new Canvas { Width = 40, Height = 40 };
            glyph.Children.Add(new Path { Data = Geometry.Parse("M20 5c-3 5-10 11-10 18l-2 4h24l-2-4C30 16 23 10 20 5Z"), Fill = Tint("#F9F4D7") });
            glyph.Children.Add(new Path { Data = Geometry.Parse("M16 29a4 4 0 0 0 8 0Z"), Fill = Tint("#FFBF63") });
            glyph.Children.Add(new Path { Data = Geometry.Parse("M14 21q0-4 4-8"), Stroke = Tint("#1A7665"), StrokeThickness = 2,
                StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round });
            return new Border { Width = 32, Height = 32, CornerRadius = new CornerRadius(10),
                Background = Tint("#075B52"), Child = new Viewbox { Child = glyph }, Margin = new Thickness(0, 0, 9, 0) };
        }

        private FrameworkElement Header()
        {
            var fold = KeyButton("Fold", State.Expanded ? "收起" : "展开", 52,
                delegate { State.Expanded = !State.Expanded; });
            var quit = KeyButton("Quit", "×", 30, Close, Brushes.Transparent, Soft);
            quit.FontSize = 21;
            quit.ToolTip = "退出雨铃";
            if (!State.Expanded)
                return Line(36, Inline(Mark(), Label("项目 " + State.Projects.Count + "   ·   任务 " + State.Tasks.Count, 14, Ink, true)), fold, quit);
            var privacy = KeyButton("Privacy", State.PrivateMode ? "显示详情" : "匿名显示",
                82, delegate { State.PrivateMode = !State.PrivateMode; }, Pine, Mint);
            return Line(36, Inline(Mark(), Label("雨铃", 18, Ink, true), Label("   Rainbell", 13, Soft)), privacy, fold, quit);
        }

        private Button Tab(bool projects)
        {
            bool selected = projects == State.ShowProjects;
            string title = projects ? "长期项目    " + State.Projects.Count : "一次任务    " + State.Tasks.Count;
            return KeyButton(projects ? "Projects" : "Tasks", title, 216,
                delegate { State.ShowProjects = projects; }, selected ? Mint : Card, selected ? Night : Soft, 36);
        }

        private FrameworkElement Row(Entry entry, int index)
        {
            bool project = State.ShowProjects;
            var body = new StackPanel();
            var title = Label(State.Title(index), 16, Ink, true);
            var done = KeyButton("Done" + index, project ? "完成一轮" : "完成", project ? 80 : 58,
                delegate { State.Complete(index); }, Pine, Mint);
            if (entry.Paused) { done.IsEnabled = false; done.Opacity = .42; }
            var option = project
                ? KeyButton("Pause" + index, entry.Paused ? "恢复" : "暂停", 54, delegate { State.TogglePause(index); })
                : KeyButton("Promote" + index, "转为长期", 80, delegate { State.Promote(index); });
            AutomationProperties.SetName(done, title.Text + " " + done.Content);
            AutomationProperties.SetName(option, title.Text + " " + option.Content);
            body.Children.Add(Line(32, title, option, done));
            if (project)
            {
                var status = entry.Paused ? "已暂停" : "进行中";
                var progress = Label(status + "   ·   已完成 " + entry.Round + " 轮", 12,
                    entry.Paused ? Amber : Mint);
                body.Children.Add(Line(21, progress));
                if (!State.PrivateMode) body.Children.Add(Line(23, Label("上次      " + entry.Latest, 13, Soft)));
            }
            body.Children.Add(Line(24, Label(State.PrivateMode ? "下一步已隐藏" : "下一步   " + entry.Next, 13,
                State.PrivateMode ? Soft : Ink)));
            return new Border {
                Background = Card, CornerRadius = new CornerRadius(15), Child = body,
                Margin = new Thickness(0, 9, 0, 0), Padding = new Thickness(15, 10, 11, 11)
            };
        }

        private void Draw(string focus = null)
        {
            var pane = new StackPanel();
            pane.Children.Add(Header());
            if (State.Expanded)
            {
                var tabs = Line(36, Tab(true), Tab(false));
                tabs.Margin = new Thickness(0, 15, 0, 4);
                pane.Children.Add(tabs);
                var entries = State.ShowProjects ? State.Projects : State.Tasks;
                for (int i = 0; i < entries.Count; i++) pane.Children.Add(Row(entries[i], i));
                if (entries.Count == 0)
                {
                    var empty = Label("一次任务已清空", 15, Mint, true);
                    empty.HorizontalAlignment = HorizontalAlignment.Center;
                    pane.Children.Add(Line(84, empty));
                }
                string summary = State.ShowProjects
                    ? State.ActiveCount + " 项进行中    " + (State.Projects.Count - State.ActiveCount) + " 项暂停"
                    : "已完成 " + State.Finished + " 项    待办 " + State.Tasks.Count + " 项";
                var note = Line(22, Label(State.Feedback.Length == 0 ? summary : State.Feedback, 12, Soft),
                    Label("演示数据 · 退出重置", 12, Soft));
                note.Margin = new Thickness(3, 9, 3, 0);
                pane.Children.Add(note);
            }
            Surface.Width = State.Expanded ? 478 : 300;
            Surface.Padding = State.Expanded ? new Thickness(18, 14, 18, 11) : new Thickness(12, 8, 10, 8);
            Surface.Child = pane;
            Fit();
            if (focus != null)
            {
                var target = FindButton(pane, focus) ?? FindButton(pane, State.ShowProjects ? "Projects" : "Tasks");
                if (target != null) target.Focus();
            }
        }

        private static Button FindButton(DependencyObject node, string name)
        {
            var button = node as Button;
            if (button != null) return button.Name == name && button.IsEnabled ? button : null;
            for (int i = 0; i < VisualTreeHelper.GetChildrenCount(node); i++)
            {
                var found = FindButton(VisualTreeHelper.GetChild(node, i), name);
                if (found != null) return found;
            }
            return null;
        }

        // Preserve the horizontal centre and keep the entire panel above the taskbar.
        private void Fit()
        {
            var area = SystemParameters.WorkArea;
            var source = PresentationSource.FromVisual(this);
            if (source != null && source.CompositionTarget != null)
            {
                var screen = Screen.FromHandle(new WindowInteropHelper(this).Handle).WorkingArea;
                area = Rect.Transform(new Rect(screen.Left, screen.Top, screen.Width, screen.Height),
                    source.CompositionTarget.TransformFromDevice);
            }
            double centre = Double.IsNaN(Left) ? area.Left + area.Width / 2 : Left + Width / 2;
            double top = Double.IsNaN(Top) ? area.Top + 12 : Top;
            Surface.Measure(new Size(Double.PositiveInfinity, Double.PositiveInfinity));
            var size = Surface.DesiredSize;
            double scale = Math.Min(1, Math.Min(area.Width / size.Width, area.Height / size.Height));
            Width = Math.Ceiling(size.Width * scale);
            Height = Math.Ceiling(size.Height * scale);
            Left = Math.Max(area.Left, Math.Min(area.Right - Width, centre - Width / 2));
            Top = Math.Max(area.Top, Math.Min(area.Bottom - Height, top));
        }

        internal Island()
        {
            Title = "雨铃 · Rainbell";
            FontFamily = new FontFamily("Microsoft YaHei UI, Microsoft YaHei, Segoe UI");
            WindowStyle = WindowStyle.None;
            ResizeMode = ResizeMode.NoResize;
            WindowStartupLocation = WindowStartupLocation.Manual;
            AllowsTransparency = true;
            Topmost = true;
            ShowActivated = false;
            Background = Brushes.Transparent;
            Surface.Background = Night;
            Surface.BorderBrush = Tint("#364047");
            Surface.BorderThickness = new Thickness(1);
            Surface.CornerRadius = new CornerRadius(26);
            Content = new Viewbox { Child = Surface, StretchDirection = StretchDirection.DownOnly };
            MouseLeftButtonDown += delegate(object sender, MouseButtonEventArgs e) {
                if (e.LeftButton == MouseButtonState.Pressed) { DragMove(); Fit(); }
            };
            PreviewKeyDown += delegate(object sender, KeyEventArgs e) {
                if (e.Key == Key.Escape && State.Expanded)
                {
                    State.Expanded = false;
                    Draw("Fold");
                    e.Handled = true;
                }
            };
            Draw();
        }

        [STAThread]
        public static int Main(string[] args)
        {
            var app = new Application();
            if (args.Length == 0) return app.Run(new Island());
            if (args[0] != "--self-test" || args.Length > 2) return 2;
            app.ShutdownMode = ShutdownMode.OnExplicitShutdown;
            try
            {
                Board.SelfTest();
                var window = new Island();
                window.Show();
                window.UpdateLayout();
                Checks.Run(window, args.Length == 2 ? args[1] : null);
                window.Close();
                return 0;
            }
            catch (Exception e)
            {
                Console.Error.WriteLine(e);
                return 1;
            }
            finally { app.Shutdown(); }
        }
    }
}
