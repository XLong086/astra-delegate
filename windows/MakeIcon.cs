// Build helper only. Compile with csc /r:System.Drawing.dll MakeIcon.cs
// Artwork follows the 40 x 40 header mark in plugins/rainbell/studio.html.in.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;

internal static class MakeIcon
{
    private static readonly int[] Sizes = { 16, 20, 24, 32, 40, 48, 64, 96, 128, 256 };

    private static void DrawMark(Graphics g, int size, int canvas)
    {
        g.Clear(Color.Transparent);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.PixelOffsetMode = PixelOffsetMode.Half;
        g.ScaleTransform(canvas / 40f, canvas / 40f);

        using (var tile = new GraphicsPath())
        using (var green = new SolidBrush(Color.FromArgb(7, 91, 82)))
        {
            tile.AddArc(0, 0, 24, 24, 180, 90);
            tile.AddArc(16, 0, 24, 24, 270, 90);
            tile.AddArc(16, 16, 24, 24, 0, 90);
            tile.AddArc(0, 16, 24, 24, 90, 90);
            tile.CloseFigure();
            g.FillPath(green, tile);
        }

        using (var bell = new GraphicsPath())
        using (var cream = new SolidBrush(Color.FromArgb(249, 244, 215)))
        {
            bell.AddBezier(20, 5, 17, 10, 10, 16, 10, 23);
            bell.AddLine(10, 23, 8, 27);
            bell.AddLine(8, 27, 32, 27);
            bell.AddLine(32, 27, 30, 23);
            bell.AddBezier(30, 23, 30, 16, 23, 10, 20, 5);
            bell.CloseFigure();
            g.FillPath(cream, bell);
        }

        // At 16 and 20 px, align the clapper's top to a pixel boundary.
        float top = size < 24 ? 30f : 29f;
        using (var gold = new SolidBrush(Color.FromArgb(255, 191, 99)))
            g.FillPie(gold, 16f, top - 4f, 8f, 8f, 0f, 180f);

        using (var shine = new Pen(Color.FromArgb(26, 118, 101), Math.Max(2f, 40f / size)))
        {
            shine.StartCap = shine.EndCap = LineCap.Round;
            // Convert SVG Q 14 17 18 13 to a cubic Bezier.
            g.DrawBezier(shine, 14f, 21f, 14f, 55f / 3f, 46f / 3f, 47f / 3f, 18f, 13f);
        }
    }

    private static byte[] RenderPng(int size)
    {
        const int samples = 4;
        using (var source = new Bitmap(size * samples, size * samples, PixelFormat.Format32bppPArgb))
        using (var result = new Bitmap(size, size, PixelFormat.Format32bppArgb))
        using (var stream = new MemoryStream())
        {
            using (var g = Graphics.FromImage(source))
                DrawMark(g, size, source.Width);

            using (var g = Graphics.FromImage(result))
            using (var edges = new ImageAttributes())
            {
                // Mirror boundary samples so the straight edges stay opaque.
                edges.SetWrapMode(WrapMode.TileFlipXY);
                g.CompositingMode = CompositingMode.SourceCopy;
                g.PixelOffsetMode = PixelOffsetMode.Half;
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.DrawImage(source, new Rectangle(0, 0, size, size),
                    0, 0, source.Width, source.Height, GraphicsUnit.Pixel, edges);
            }

            int last = size - 1;
            // A bicubic filter can leave faint color beyond the curve at 16 px.
            foreach (int x in new[] { 0, last })
            foreach (int y in new[] { 0, last })
            {
                if (result.GetPixel(x, y).A > 10)
                    throw new InvalidDataException("Opaque corner at icon size " + size);
                result.SetPixel(x, y, Color.FromArgb(0, 0, 0, 0));
            }
            if (result.GetPixel(size / 2, size / 2).A < 250)
                throw new InvalidDataException("Unexpected alpha at icon size " + size);

            result.Save(stream, ImageFormat.Png);
            return stream.ToArray();
        }
    }

    public static int Main(string[] args)
    {
        if (args.Length != 1 || String.IsNullOrWhiteSpace(args[0]))
        {
            Console.Error.WriteLine("Usage: MakeIcon.exe <output.ico>");
            return 2;
        }

        byte[][] frames = Array.ConvertAll<int, byte[]>(Sizes, RenderPng);
        using (var output = new BinaryWriter(File.Create(args[0])))
        {
            output.Write((ushort)0);
            output.Write((ushort)1); // ICONDIR, type ICO
            output.Write((ushort)frames.Length);
            int offset = 6 + 16 * frames.Length;
            for (int i = 0; i < frames.Length; i++)
            {
                byte dimension = (byte)(Sizes[i] == 256 ? 0 : Sizes[i]);
                output.Write(dimension);
                output.Write(dimension);
                output.Write((ushort)0); // palette count and reserved byte
                output.Write((ushort)1); // planes
                output.Write((ushort)32);
                output.Write(frames[i].Length);
                output.Write(offset);
                offset = checked(offset + frames[i].Length);
            }
            foreach (byte[] frame in frames)
                output.Write(frame);
        }
        return 0;
    }
}
