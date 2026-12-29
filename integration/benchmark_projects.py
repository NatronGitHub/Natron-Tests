#!/usr/bin/env python3
"""Times the renders of integration projects, as runTests.sh renders them, several runs each.

Each run renders one node of a project to JPEG files (quality 85), with the writer that
runTests.sh adds, in a fresh NatronRenderer, with an empty disk cache of its own (so that no run
reads the images of another). The runs of the projects alternate (A, B, A, B...), so that a
change of the machine's load affects them alike. For each run it records:

- the wall time of NatronRenderer, start-up and project load included;
- the render time: from the "Rendering started" line that NatronRenderer prints after the
  project load to its last "Frame: N" line, and the render time per frame, that time divided
  by the number of frames. NatronRenderer renders several frames at once, so this is the time
  per frame of the whole render, not the time of one frame alone.

It prints one Markdown table row per project (median, minimum and maximum over the runs) and
writes every run to WORK/runs.csv. NatronRenderer runs through $NATRON_WRAPPER when it is set,
which must pass NatronRenderer's output on line by line, as it comes: the times are those at
which the lines arrive (the script sets NATRON_LLDB_PASSTHROUGH=1, which an lldb wrapper may read
for that).

Usage:
  benchmark_projects.py --natron-renderer PATH --work /tmp/DIR --runs 5 --frames 1-40
                        DIR/OLD.ntp:NODE DIR/NEW.ntp:NODE
"""

import argparse
import os
import shutil
import statistics
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import diff_projects  # pylint: disable=wrong-import-position


def run_once(args, ntp, node, frames, tag):
    """One timed render; returns (wall, render, frames seen)."""
    work = os.path.join(args.work, tag)
    if os.path.isdir(work):
        shutil.rmtree(work)
    os.makedirs(work)
    outdir = os.path.join(work, 'out')
    os.makedirs(outdir)
    script = os.path.join(work, 'writer.py')
    with open(script, 'w') as f:
        f.write(diff_projects.writer_script([node], outdir, frames, 'jpg'))
    env = dict(os.environ)
    env['NATRON_DISK_CACHE_PATH'] = os.path.join(work, 'cache')
    # the times are those at which the lines arrive: a wrapper must pass them on as they come
    env.setdefault('NATRON_LLDB_PASSTHROUGH', '1')
    cmd = ['timeout', '-s', 'TERM', str(args.timeout)]
    if diff_projects.WRAPPER:
        cmd.append(diff_projects.WRAPPER)
    cmd += [args.natron_renderer, '--no-settings', '--setting', 'useStdOFXPluginsLocation=False',
            '-w', 'probe_' + node.replace('.', '_'), '-l', script,
            diff_projects.project_copy(ntp, work, 'project')]
    t0 = time.monotonic()
    loaded = last = None
    seen = set()
    with open(os.path.join(work, 'render.log'), 'w') as log:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, env=env, universal_newlines=True)
        for line in p.stdout:
            t = time.monotonic() - t0
            log.write('%.3f %s' % (t, line))
            if loaded is None and '==> Rendering started' in line:
                loaded = t
            if '==> Frame: ' in line:
                last = t
                seen.add(line.split('==> Frame: ')[1].split(',')[0])
        rc = p.wait()
    wall = time.monotonic() - t0
    missing = [f for f in frames
               if not os.path.exists(os.path.join(outdir, '%s.%d.jpg' % (node, f)))]
    if rc or missing or last is None:
        sys.exit('%s: exit %d, missing frames %s, see %s' % (tag, rc, missing, work))
    if loaded is None or last <= loaded:
        sys.exit('%s: no "Rendering started" line before the last frame (output buffered?), '
                 'see %s' % (tag, work))
    shutil.rmtree(os.path.join(work, 'cache'), ignore_errors=True)
    return wall, last - loaded, len(seen)


def main():
    """Times the projects that the command line names and prints the table."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--natron-renderer', required=True)
    ap.add_argument('--work', required=True)
    ap.add_argument('--runs', type=int, default=5)
    ap.add_argument('--frames', required=True)
    ap.add_argument('--timeout', type=int, default=3600)
    ap.add_argument('projects', nargs='+', help='PROJECT.ntp:NODE')
    args = ap.parse_args()
    if not os.path.isabs(args.work):
        sys.exit('--work must be an absolute path')
    frames = diff_projects.parse_frames(args.frames)
    projects = [tuple(p.rsplit(':', 1)) for p in args.projects]
    results = {p: [] for p in projects}  # the same project may be timed at several nodes
    os.makedirs(args.work, exist_ok=True)
    with open(os.path.join(args.work, 'runs.csv'), 'w') as csv:
        csv.write('project,node,run,wall_s,render_s,per_frame_s\n')
        for r in range(args.runs):
            for ntp, node in projects:
                tag = '%s-%s-%d' % (os.path.splitext(os.path.basename(ntp))[0],
                                    node.replace('.', '_'), r)
                wall, render, n = run_once(args, os.path.abspath(ntp), node, frames, tag)
                results[(ntp, node)].append((wall, render, render / len(frames)))
                csv.write('%s,%s,%d,%.2f,%.2f,%.3f\n' % (os.path.basename(ntp), node, r, wall,
                                                         render, render / len(frames)))
                csv.flush()
                print('%s run %d: wall %.1f s, render %.1f s, %d frames'
                      % (tag, r, wall, render, n))
    print('| Project | Node | Frames | Runs | Wall (s), median [min-max] '
          '| Render per frame (s), median [min-max] |')
    print('|---|---|---|---|---|---|')
    for ntp, node in projects:
        w = [x[0] for x in results[(ntp, node)]]
        f = [x[2] for x in results[(ntp, node)]]
        print('| %s | %s | %s | %d | %.1f [%.1f-%.1f] | %.3f [%.3f-%.3f] |' % (
            os.path.basename(ntp), node, args.frames, len(w), statistics.median(w), min(w),
            max(w), statistics.median(f), min(f), max(f)))


if __name__ == '__main__':
    main()
