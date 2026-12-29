using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace Rainbell
{
    // Exercise the same window and routed events as the portable application.
    internal static class Checks
    {
        private static void Require(bool ok, string step)
        {
            if (!ok) throw new InvalidOperationException("UI check failed: " + step);
        }

        private static IEnumerable<T> Find<T>(DependencyObject node) where T : FrameworkElement
        {
            T match = node as T;
            if (match != null && match.IsVisible) yield return match;
            for (int i = 0; i < VisualTreeHelper.GetChildrenCount(node); i++)
                foreach (T child in Find<T>(VisualTreeHelper.GetChild(node, i)))
                    yield return child;
        }

        private static string Labels(Island w)
        {
            StringBuilder labels = new StringBuilder();
            foreach (TextBlock label in Find<TextBlock>(w.Surface))
                labels.AppendLine(label.Text);
            return labels.ToString();
        }

        private static Button ActionButton(Island w, string name)
        {
            foreach (Button button in Find<Button>(w.Surface))
                if (button.Name == name) return button;
            return null;
        }

        private static void Click(Island w, string name)
        {
            Button button = ActionButton(w, name);
            Require(button != null && button.IsEnabled && button.ActualWidth > 0
                && button.ActualHeight > 0, name);
            button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            w.UpdateLayout();
        }

        private static void NoDetails(Island w)
        {
            string labels = Labels(w);
            foreach (var list in new[] { w.State.Projects, w.State.Tasks })
                foreach (Entry e in list)
                    Require(!labels.Contains(e.Name) && !labels.Contains(e.Next)
                        && (e.Round == 0 || !labels.Contains(e.Latest)), "hidden details");
        }

        // Render the WPF surface alone. No desktop capture or other windows.
        private static void Render(Island w, string directory, string file)
        {
            if (directory == null) return;
            Border root = w.Surface;
            RenderTargetBitmap image = new RenderTargetBitmap(
                (int)Math.Ceiling(root.ActualWidth * 2), (int)Math.Ceiling(root.ActualHeight * 2),
                192, 192, PixelFormats.Pbgra32);
            image.Render(root);
            PngBitmapEncoder encoder = new PngBitmapEncoder();
            encoder.Frames.Add(BitmapFrame.Create(image));
            using (FileStream stream = File.Create(Path.Combine(directory, file))) encoder.Save(stream);
        }

        internal static void Run(Island w, string pngDirectory)
        {
            w.UpdateLayout();
            Board b = w.State;
            Require(w.IsVisible && w.Topmost && b.Expanded && b.ShowProjects && b.PrivateMode
                && Labels(w).Contains(b.Title(0)), "initial window");
            NoDetails(w);
            Click(w, "Privacy");
            Entry first = b.Projects[0];
            Require(!b.PrivateMode && Labels(w).Contains(first.Name)
                && Labels(w).Contains(first.Next), "project details");
            Click(w, "Done0");
            Require(first.Round == 1 && b.Projects.Count == 2 && Labels(w).Contains(first.Latest)
                && Labels(w).Contains(first.Next), "project retained");
            Render(w, pngDirectory, "projects.png");

            Click(w, "Fold");
            Require(!b.Expanded && ActionButton(w, "Done0") == null
                && ActionButton(w, "Quit") != null, "compact controls");
            NoDetails(w);
            Render(w, pngDirectory, "compact.png");
            Click(w, "Fold");
            Require(b.Expanded && first.Round == 1, "restored project");
            Click(w, "Pause0");
            Button done = ActionButton(w, "Done0");
            Require(b.ActiveCount == 1 && first.Paused && (done == null || !done.IsEnabled),
                "paused project");
            Click(w, "Pause0");
            done = ActionButton(w, "Done0");
            Require(b.ActiveCount == 2 && !first.Paused && first.Round == 1
                && done != null && done.IsEnabled, "resumed project");

            if (b.PrivateMode) Click(w, "Privacy");
            Click(w, "Tasks");
            Require(!b.ShowProjects && Labels(w).Contains(b.Tasks[0].Name), "task details");
            Render(w, pngDirectory, "tasks.png");
            Click(w, "Privacy");
            NoDetails(w);
            Click(w, "Done0");
            Require(b.Finished == 1 && b.Tasks.Count == 1 && b.Projects.Count == 2
                && Labels(w).Contains(b.Title(0)), "one-off task removed");
            Entry remaining = b.Tasks[0];
            Click(w, "Promote0");
            Require(b.ShowProjects && b.Tasks.Count == 0 && b.Projects.Count == 3
                && b.Projects[2] == remaining && Labels(w).Contains(b.Title(2)), "promotion");
            NoDetails(w);
            Click(w, "Tasks");
            Require(!b.ShowProjects && ActionButton(w, "Done0") == null
                && ActionButton(w, "Promote0") == null, "empty task list");
            Click(w, "Projects");
            Require(b.ShowProjects && first.Round == 1, "return to projects");

            Island fresh = new Island();
            try
            {
                fresh.Show();
                fresh.UpdateLayout();
                Require(fresh.State.PrivateMode && fresh.State.Finished == 0
                    && fresh.State.Projects[0].Round == 0, "fresh window");
                Click(fresh, "Privacy");
                Click(fresh, "Tasks");
                Click(fresh, "Promote1");
                Click(fresh, "Tasks");
                Click(fresh, "Promote0");
                Click(fresh, "Done3");
                Require(fresh.State.Projects.Count == 4 && fresh.State.Tasks.Count == 0
                    && fresh.State.Projects[3].Round == 1 && fresh.State.Projects[2].Round == 0,
                    "four projects");
            }
            finally { fresh.Close(); }
        }
    }
}
