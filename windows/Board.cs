using System;
using System.Collections.Generic;
using System.Globalization;

namespace Rainbell
{
    internal sealed class Entry
    {
        private readonly string[] steps;
        internal int Number;
        internal readonly string Name;
        internal int Round;
        internal bool Paused;
        internal string State = "active", Date = "";
        internal int Threads;

        internal Entry(int number, string name, params string[] steps)
        {
            Number = number;
            Name = name;
            this.steps = steps;
        }

        internal string Next
        {
            get { return steps[Round % steps.Length]; }
        }

        internal string Latest
        {
            get { return Round == 0 ? "尚未完成首轮" : steps[(Round - 1) % steps.Length] + " · 刚刚"; }
        }
    }

    internal sealed class Board
    {
        internal readonly List<Entry> Projects = new List<Entry>();
        internal readonly List<Entry> Tasks = new List<Entry>();
        internal readonly bool Demo;
        internal string Notice { get; private set; }
        internal string Updated { get; private set; }
        private string stamp;

        internal bool ShowProjects { get; set; }
        internal bool PrivateMode { get; set; }
        internal bool Expanded { get; set; }
        internal int Finished { get; private set; }
        internal string Feedback { get; set; }

        internal Board(bool demo)
        {
            Demo = demo;
            Notice = demo ? "" : "正在读取本机看板";
            Updated = "";
            if (demo)
            {
                Projects.Add(new Entry(1, "海岸图鉴", "核对潮间带条目", "复查地图标记", "挑选下期主题"));
                Projects.Add(new Entry(2, "街角放映室", "整理下周片单", "校对海报日期", "核对下场安排"));
                Tasks.Add(new Entry(1, "校对邀请函", "检查时间和地点", "整理新一轮校对项"));
                Tasks.Add(new Entry(2, "挑选封面图", "对比两张构图", "准备下一组候选图"));
            }
            ShowProjects = true;
            PrivateMode = true;
            Expanded = true;
            Feedback = "";
        }

        internal bool Refresh(Projection data)
        {
            if (Demo || data.Stamp == stamp) return false;
            stamp = data.Stamp;
            Notice = data.Notice;
            Updated = data.Updated;
            PrivateMode = true;
            Projects.Clear();
            Tasks.Clear();
            Projects.AddRange(data.Projects);
            Tasks.AddRange(data.Tasks);
            return true;
        }

        internal int ActiveCount
        {
            get
            {
                int count = 0;
                foreach (Entry project in Projects)
                    if (project.State == "active" && !project.Paused) count++;
                return count;
            }
        }

        internal string Title(int index)
        {
            Entry entry = (ShowProjects ? Projects : Tasks)[index];
            if (!PrivateMode) return entry.Name;
            return (ShowProjects ? "项目 " : "任务 ") + entry.Number.ToString("D2", CultureInfo.InvariantCulture);
        }

        internal string Detail(int index)
        {
            return PrivateMode ? "下一步已隐藏" : "下一步  " + (ShowProjects ? Projects : Tasks)[index].Next;
        }

        internal void Complete(int index)
        {
            if (!Demo) return;
            if (ShowProjects)
            {
                if (index < 0 || index >= Projects.Count || Projects[index].Paused) return;
                Projects[index].Round++;
                Feedback = "已完成一轮，项目继续保留";
            }
            else
            {
                if (index < 0 || index >= Tasks.Count) return;
                Tasks.RemoveAt(index);
                Finished++;
                Feedback = "已从活跃任务移除，项目数不变";
            }
        }

        internal void TogglePause(int index)
        {
            if (!Demo) return;
            if (index < 0 || index >= Projects.Count) return;
            Entry project = Projects[index];
            project.Paused = !project.Paused;
            Feedback = project.Paused ? "项目已暂停，进度保留" : "项目已恢复";
        }

        internal void Promote(int index)
        {
            if (!Demo) return;
            if (index < 0 || index >= Tasks.Count) return;
            Entry entry = Tasks[index];
            Tasks.RemoveAt(index);
            entry.Number = Projects.Count + 1;
            Projects.Add(entry);
            ShowProjects = true;
            Feedback = "已转为长期项目，保留原来的下一步";
        }

        private static void Check(bool condition, string message)
        {
            if (!condition) throw new InvalidOperationException(message);
        }

        internal static void SelfTest()
        {
            Board b = new Board(true);
            Check(b.Expanded && b.ShowProjects && b.PrivateMode && b.ActiveCount == 2, "初始状态");
            Check(b.Title(0) == "项目 01" && b.Detail(0) == "下一步已隐藏", "默认匿名");
            b.PrivateMode = false;
            Entry first = b.Projects[0];
            Check(b.Title(0) == first.Name && first.Latest == "尚未完成首轮", "首轮详情");
            string next = first.Next;
            b.Complete(0);
            Check(b.Projects.Count == 2 && first.Round == 1 && first.Latest == next + " · 刚刚"
                && b.Detail(0) == "下一步  复查地图标记", "完成一轮");
            b.TogglePause(0);
            b.Complete(0);
            Check(b.ActiveCount == 1 && first.Round == 1, "暂停时保留进度");
            b.TogglePause(0);
            Check(b.ActiveCount == 2, "恢复项目");
            b.Complete(0);
            b.Complete(0);
            Check(first.Round == 3 && first.Next == next && first.Latest == "挑选下期主题 · 刚刚", "项目轮转");

            b.ShowProjects = false;
            b.PrivateMode = true;
            Check(b.Title(1) == "任务 02" && b.Detail(1) == "下一步已隐藏", "任务匿名");
            b.Complete(0);
            Check(b.Title(0) == "任务 02" && b.Projects.Count == 2 && b.Tasks.Count == 1
                && b.Finished == 1, "任务移除后保留原编号");
            string promotedNext = b.Tasks[0].Next;
            b.Promote(0);
            Check(b.Projects.Count == 3 && b.Tasks.Count == 0 && b.Projects[2].Next == promotedNext,
                "转为长期后保留下一步");
            Check(b.ShowProjects && b.Finished == 1 && b.Title(2) == "项目 03", "转为长期后切回项目");
            b.Complete(2);
            b.Complete(2);
            Check(b.Projects[2].Round == 2 && b.Projects[2].Next == promotedNext, "转为长期后的轮转");
            b.ShowProjects = false;
            b.Complete(0);
            b.Promote(0);
            Check(!b.ShowProjects && b.Finished == 1 && b.Projects.Count == 3, "空任务列表");
        }
    }
}
