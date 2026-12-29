using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;

namespace Rainbell
{
    // Only the small, local display projection produced by the plugin is opened.
    // No SQLite provider, process invocation, HTML, remote resources, or writeback.
    internal sealed class Projection
    {
        private const int MaxBytes = 512 * 1024;
        internal readonly List<Entry> Projects = new List<Entry>();
        internal readonly List<Entry> Tasks = new List<Entry>();
        internal readonly string Stamp, Notice, Updated;
        internal bool Enabled { get { return Notice == ""; } }

        private Projection(string stamp, string notice, string updated = "")
        {
            Stamp = stamp;
            Notice = notice;
            Updated = updated;
        }

        private static readonly Projection Waiting = new Projection("setup", "请先在 Codex 中设置雨铃");
        private static readonly Projection Pending = new Projection("pending", "等待雨铃更新看板");
        private static readonly Projection Unavailable = new Projection("unavailable", "无法读取本机看板");
        private static readonly Projection Paused = new Projection("paused", "雨铃学习已暂停");

        private static void LocalOnly(string path)
        {
            if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
                throw new InvalidDataException();
        }

        internal static Projection Read()
        {
            try
            {
                string local = Environment.GetEnvironmentVariable("LOCALAPPDATA");
                if (String.IsNullOrEmpty(local) || local.Length < 3 || local[1] != ':' || local[2] != '\\')
                    return Unavailable;
                var root = new DirectoryInfo(Path.Combine(local, "Rainbell"));
                if (!root.Exists) return Waiting;
                for (DirectoryInfo d = root; d != null; d = d.Parent) LocalOnly(d.FullName);
                string database = Path.Combine(root.FullName, "knowledge.sqlite3");
                string snapshot = Path.Combine(root.FullName, "panel.json");
                if (!File.Exists(database)) return Waiting;
                LocalOnly(database);
                if (!File.Exists(snapshot)) return Pending;
                LocalOnly(snapshot);
                // A newer transaction may have invalidated the previous projection.
                if (File.GetLastWriteTimeUtc(snapshot) < File.GetLastWriteTimeUtc(database)) return Pending;
                using (var file = new FileStream(snapshot, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                {
                    long size = file.Length;
                    if (size == 0 || size > MaxBytes) return Unavailable;
                    using (var reader = new BinaryReader(file))
                    {
                        byte[] bytes = reader.ReadBytes((int)size);
                        if (bytes.Length != size) return Unavailable;
                        return Parse(bytes);
                    }
                }
            }
            catch (Exception) { return Unavailable; }
        }

        private static string Field(IDictionary<string, object> data, string key, int limit)
        {
            var value = data[key] as string;
            if (value == null || value.Length > limit) throw new InvalidDataException();
            foreach (char c in value)
                if (Char.IsControl(c) || (c >= 0x202A && c <= 0x202E) || (c >= 0x2066 && c <= 0x2069))
                    throw new InvalidDataException();
            return value;
        }

        private static string Date(IDictionary<string, object> data, string key, bool clock)
        {
            string value = Field(data, key, 16);
            DateTime date;
            if (value != "" && !DateTime.TryParseExact(value, clock ? "yyyy-MM-dd HH:mm" : "yyyy-MM-dd",
                CultureInfo.InvariantCulture, DateTimeStyles.None, out date)) throw new InvalidDataException();
            return value;
        }

        private static void Items(object value, List<Entry> list, bool project)
        {
            IList rows = value as IList;
            if (rows == null || rows.Count > 100) throw new InvalidDataException();
            foreach (object row in rows)
            {
                var data = row as IDictionary<string, object>;
                if (data == null || data.Count != (project ? 5 : 2)) throw new InvalidDataException();
                string name = Field(data, "name", 180);
                if (String.IsNullOrWhiteSpace(name)) throw new InvalidDataException();
                string state = project ? Field(data, "state", 8) : "once";
                string next = project ? Field(data, "next", 512) : "";
                if (project && state != "active" && state != "paused" && state != "done" && state != "unknown")
                    throw new InvalidDataException();
                if (state != "active" && next != "") throw new InvalidDataException();
                int threads = project ? (int)data["threads"] : 0;
                if (project && threads < 1) throw new InvalidDataException();
                list.Add(new Entry(list.Count + 1, name, next) {
                    State = state, Threads = threads, Date = Date(data, project ? "updated" : "date", false)
                });
            }
        }

        internal static Projection Parse(byte[] bytes)
        {
            try
            {
                string json = new UTF8Encoding(false, true).GetString(bytes);
                var parser = new JavaScriptSerializer { MaxJsonLength = MaxBytes, RecursionLimit = 6 };
                var data = parser.DeserializeObject(json) as IDictionary<string, object>;
                if (data == null || !(data["enabled"] is bool)) return Unavailable;
                if (!(bool)data["enabled"]) return Paused;
                if (data.Count != 4) return Unavailable;
                string stamp;
                using (var sha = SHA256.Create()) stamp = Convert.ToBase64String(sha.ComputeHash(bytes));
                var result = new Projection(stamp, "", Date(data, "updated", true));
                Items(data["projects"], result.Projects, true);
                Items(data["oneoffs"], result.Tasks, false);
                return result;
            }
            catch (Exception) { return Unavailable; }
        }
    }
}
