"""Offline checks for the per-user recorder. Never contact the real systemd or IPC."""
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import struct
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1] / 'services/optional/freeze-watch'


class Recorder(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.watch = runpy.run_path(str(ROOT / 'freeze-watch'))
        self.scope = self.watch['watch'].__globals__
        self.scope['STATE'] = self.home/'events'
        self.scope.update(start_frames=lambda: self.watch['FrameProbe'](),
                          device_snapshot=lambda _: ({}, {}))

    def test_thresholds(self):
        row = dict(interval_ms=1000, hypr_ms=.15, memory_psi_ms=0, cpu_psi_ms=0, io_psi_ms=0)
        self.assertEqual(self.watch['triggers'](row), [])
        for field, value, reason in [('hypr_ms', 250, 'ipc'), ('hypr_ms', 'timeout', 'timeout'),
                                     ('interval_ms', 1750, 'scheduling'), ('memory_psi_ms', 150, 'memory'),
                                     ('cpu_psi_ms', 650, 'cpu'), ('io_psi_ms', 250, 'io')]:
            self.assertEqual(self.watch['triggers']({**row, field: value}), [reason])

    def test_btrfs_only_triggers_on_fresh_commit_or_new_record(self):
        baseline = dict(ts='0', t=0, commits=10, last_ms=17774, peak_ms=17774,
                        total=1, idle=1, cpu=0, memory=0, io=0)
        def measure(**changes):
            curr = dict(baseline, t=1, **changes)
            row = self.watch['delta'](baseline, curr, .1)
            return self.watch['triggers'](row)
        self.assertEqual(measure(), [])
        self.assertEqual(measure(commits=11, last_ms=499), [])
        self.assertEqual(measure(commits=11, last_ms=500), ['btrfs'])
        self.assertEqual(measure(commits=12, last_ms=2, peak_ms=18000), ['btrfs'])
        self.assertEqual(measure(commits=1, peak_ms=19000), [])

    def test_independent_triggers_and_rolling_minute(self):
        saved = []
        ticks = iter(range(65))
        def sample(*_):
            t = next(ticks)
            return dict(ts=str(t), t=t, boot=t, total=t*1000, idle=t*700,
                        io=400000*max(0,t-60), cpu=0, memory=0, avail=1000, swap=12,
                        commits=int(t>=62), last_ms=800)
        probe = Mock()
        probe.collect.side_effect = lambda: {'DP-1': dict(latency_ms=250 if probe.collect.call_count>=63 else 249,
                                                        count=4, hw_count=4, gap_ms=550)}
        self.scope.update(live_socket=lambda: ('socket', 7), sample=sample, start_frames=lambda: probe,
                          hardware=lambda: (None, None, self.home/'sda/stat'), io_snapshot=lambda _: ({}, 0, {}),
                          proc_table=lambda: (0, {}), save=saved.append, kernel=lambda: [],
                          processes=lambda *_: {}, probe=lambda _: .1)
        with patch('time.sleep'), patch('signal.signal'), self.assertRaises(StopIteration):
            self.watch['watch']()
        self.assertEqual([e['reason'] for e in saved], [['io'], ['btrfs','io'], ['frames','io']])
        latest = saved[-1]
        self.assertEqual([r['ts'] for r in latest['samples']], list(map(str, range(4,64))))
        self.assertEqual([r['ts'] for r in latest['disk_io']['history']], list(map(str, range(4,64))))
        self.watch['save'](latest)
        # Check the public CLI against the same report via the real saver.
        with patch('sys.stdout', new_callable=io.StringIO) as out:
            self.watch['cli']('frames')
            self.assertIn('DP-1 250 мс', out.getvalue())
            self.assertIn('Btrfs 800 мс', out.getvalue())

    def test_rotation_and_access(self):
        for i in range(30):
            self.watch['save']({'index': i})
        files = self.watch['reports']()
        self.assertEqual([json.loads(p.read_bytes())['index'] for p in files], list(range(29, 5, -1)))
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in files))
        self.assertEqual(self.scope['STATE'].stat().st_mode & 0o777, 0o700)
        with self.assertRaises(ValueError):
            self.watch['save']({'note': 'x' * self.watch['REPORT_LIMIT']})

    def test_kernel_only_records_categories(self):
        event = json.dumps({'MESSAGE': 'GPU reset private message', '__REALTIME_TIMESTAMP': '123000'})
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, stdout=event)):
            self.assertEqual(self.watch['kernel'](), [[123, 'gpu']])
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, stdout='')):
            self.assertEqual(self.watch['kernel'](), [])

    def test_io_counts_only_changes_and_scopes_with_a_baseline(self):
        old = {(11, 5): ('worker', 500, 300, 30), (12, 6): ('quiet', 90, 30, 0)}
        new = {**old, (11, 5): ('worker', 560, 330, 40)}
        previous = (old, 4, {'app.scope': (1000, 900), 'gone.scope': (200, 100)})
        current = (new, 3, {'app.scope': (1200, 905), 'new.scope': (800, 700)})
        result = self.watch['io_delta'](previous, current, 10)
        self.assertEqual((result['readable'], result['total']), (2, 3))
        self.assertEqual(result['rows'], [dict(pid=11, start_ticks=5, name='worker',
                                                read_bytes=60, write_bytes=30, cancelled_write_bytes=10)])
        self.assertEqual(result['groups'], {'app.scope': dict(read_bytes=200, write_bytes=5)})

    def test_io_pid_reuse_and_newly_readable_processes(self):
        boot = 10
        start = boot * os.sysconf('SC_CLK_TCK')
        old = {(42, 7): ('gone', 1000, 800, 60), (43, 8): ('lost', 1, 2, 3)}
        new = {(42, start + 1): ('new', 20, 15, 2),
               (44, start - 1): ('newly-readable', 3000, 550, 70),
               (45, start): ('boundary', 100, 200, 0)}
        result = self.watch['io_delta']((old, 4, {}), (new, 5, {}), boot)
        self.assertEqual((result['readable'], result['total']), (3, 5))
        self.assertEqual(result['rows'], [dict(pid=42, start_ticks=start + 1, name='new',
                                                read_bytes=20, write_bytes=15, cancelled_write_bytes=2)])

    def test_io_counter_reset_skips_entire_process(self):
        previous = ({(9, 1): ('worker', 10, 10, 10)}, 1, {})
        for counts in [(0, 40, 20), (20, 0, 20), (20, 40, 0)]:
            with self.subTest(counts=counts):
                current = ({(9, 1): ('worker', *counts)}, 1, {})
                self.assertEqual(self.watch['io_delta'](previous, current, 10)['rows'], [])

    def test_io_top_combines_intervals_and_keeps_both_directions(self):
        def row(pid, start, read, write, cancelled=0):
            return dict(pid=pid, start_ticks=start, name='worker', read_bytes=read,
                        write_bytes=write, cancelled_write_bytes=cancelled)

        rows = [row(3, 10, 60, 10, 2), row(3, 10, 70, 5, 1), row(3, 20, 2, 160, 4),
                row(4, 10, 120, 110)]
        self.assertCountEqual(self.watch['io_top'](rows, 1),
                              [row(3, 10, 130, 15, 3), row(3, 20, 2, 160, 4)])
        self.assertCountEqual(self.watch['io_top'](rows, 2),
                              [row(3, 10, 130, 15, 3), row(3, 20, 2, 160, 4), row(4, 10, 120, 110)])

    def test_pressure_does_not_hide_desktop_timeout(self):
        saved = []
        clock = iter(range(12))
        delays = iter([.1, 'timeout', 'timeout', 45, 30, 30, 'timeout', 'timeout', 15, 15, 15])

        def sample(*_):
            t = next(clock)
            return dict(ts=str(t), t=t, boot=t + 500*(t >= 9), total=t*1000, idle=t*700,
                        io=400000*t, cpu=0, memory=0, avail=1000, swap=12)

        self.scope.update(live_socket=lambda: ('socket', 7), sample=sample,
                          hardware=lambda: (None, None, self.home/'sda/stat'),
                          io_snapshot=lambda device: ({}, 0, {}),
                          proc_table=lambda: (0, {}), save=saved.append, kernel=lambda: [],
                          processes=lambda *_: {}, probe=lambda _: next(delays))
        with patch('time.sleep'), patch('signal.signal'), self.assertRaises(StopIteration):
            self.watch['watch']()
        self.assertEqual([e['reason'] for e in saved], [['io'], ['timeout', 'io']])

    def test_io_snapshot_reads_storage_bytes_and_ignores_missing_or_broken_pid(self):
        for pid in ('1', '2', '3'):
            proc = self.home/pid
            proc.mkdir()
            (proc/'stat').write_text(pid + ' (a)b\nc) R ' + '0 '*18 + '500 0 0\n')
        (self.home/'1/io').write_text('rchar: 90000\nwchar: 81000\nread_bytes: 4096\n'
                                      'write_bytes: 8192\ncancelled_write_bytes: 1024\n')
        (self.home/'2/io').write_text('read_bytes: bad\n')
        with patch('os.scandir', return_value=os.scandir(self.home)):
            procs, total, groups = self.watch['io_snapshot'](self.home/'no-device')
        self.assertEqual(total, 3)
        self.assertEqual(procs, {(1, 500): ('a_b_c', 4096, 8192, 1024)})
        self.assertEqual(groups, {})

    def test_io_groups_match_root_device_and_skip_missing_data(self):
        device = self.home/'sda'
        device.mkdir()
        (device/'dev').write_text('8:0\n')
        (self.home/'io.stat').write_text('8:01 rbytes=99 wbytes=99\n253:0 rbytes=90 wbytes=90\n'
                                        '8:0 wbytes=15 rios=42 rbytes=3\n')
        self.scope['CGROUPS'] = {'user': self.home, 'system': self.home/'missing'}
        self.assertEqual(self.watch['io_groups'](device), {'user': (3, 15)})
        (self.home/'io.stat').write_text('8:0 rios=3\n')
        self.assertEqual(self.watch['io_groups'](device), {})

    def test_io_watch_resets_after_suspend_and_preserves_exited_process(self):
        saved = []
        ticks = iter(range(5))
        counts = iter([0, 1000000, 2000000, 2004096, None])

        def sample(*_):
            t = next(ticks)
            return dict(ts=str(t), t=t, boot=t + 500*(t >= 2), total=t*1000, idle=t*700,
                        io=400000*(t == 4), cpu=0, memory=0, avail=1000, swap=12)

        def snapshot(_):
            n = next(counts)
            return ({(5, 1): ('writer', 0, n, 0)} if n is not None else {}, 1, {})

        self.scope.update(live_socket=lambda: ('socket', 7), sample=sample,
                          hardware=lambda: (None, None, self.home/'sda/stat'), io_snapshot=snapshot,
                          proc_table=lambda: (0, {}), save=saved.append, kernel=lambda: [],
                          processes=lambda *_: {}, probe=lambda _: .1)
        with patch('time.sleep'), patch('signal.signal'), self.assertRaises(StopIteration):
            self.watch['watch']()
        self.assertEqual(len(saved), 1)
        disk = saved[0]['disk_io']
        self.assertEqual([frame['ts'] for frame in disk['history']], ['3', '4'])
        self.assertEqual(disk['history'][-1]['rows'], [])
        self.assertEqual(disk['window_ms'], 2000)
        self.assertEqual(disk['top'][0]['write_bytes'], 4096)

    def test_io_report_ranks_full_window_and_works_with_legacy_events(self):
        frames = []
        for i in range(6):
            rows = [dict(pid=10*i+j, start_ticks=1, name='reader', read_bytes=8192,
                         write_bytes=0, cancelled_write_bytes=0) for j in range(6)]
            rows.append(dict(pid=99, start_ticks=2, name='regular', read_bytes=4096,
                             write_bytes=0, cancelled_write_bytes=0))
            frames.append(dict(ts=f'2026-01-01T00:00:0{i}.000', interval_ms=1000,
                               readable=7, total=9, groups={}, rows=rows))
        disk = self.watch['io_report'](Path('sda'), frames)
        self.assertEqual(disk['intervals'], 5)
        self.assertEqual(disk['top'][0]['read_bytes'], 5*4096)
        self.assertEqual(len(disk['history'][0]['rows']), 3)
        event = dict(time='now', reason=['io'], samples=[dict(io_psi_ms=300)]*5 + [
            dict(io_psi_ms=400, disk_read=1, disk_write=2, disk_busy_ms=300, commit_ms=800)])
        self.watch['save'](event)
        with patch('sys.stdout', new_callable=io.StringIO) as out:
            self.watch['cli']('io')
            self.assertIn('ещё нет счётчиков', out.getvalue())
        self.watch['save'](dict(event, disk_io=disk))
        with patch('sys.stdout', new_callable=io.StringIO) as out:
            self.watch['cli']('io')
            self.assertIn('regular (99) 20.0 КиБ', out.getvalue())
            self.assertIn('Btrfs 800 мс', out.getvalue())
            self.assertEqual(out.getvalue().count('доступно PID 7/9'), 6)

    def test_report_limit_keeps_latest_io_and_summary(self):
        history = [dict(ts=str(i), rows=['я'*500]*6) for i in range(60)]
        path = self.watch['save'](dict(disk_io=dict(history=history, top=['writer'])))
        self.assertLessEqual(path.stat().st_size, self.watch['REPORT_LIMIT'])
        disk = json.loads(path.read_bytes())['disk_io']
        self.assertEqual(len(disk['history']), 60)
        self.assertEqual(len(disk['history'][-1]['rows']), 6)
        self.assertEqual(disk['history'][-1]['ts'], '59')
        self.assertEqual(disk['top'], ['writer'])


    def frame_probe(self):
        probe = self.watch['FrameProbe']()
        probe.pres, probe.free, probe.next_id = 4, [], 20
        probe.sock = Mock()
        probe.layers, probe.pending = {}, {}
        state = dict(name='DP-1', surface=7, buf=8, on=True, ready=True, pending=False, last=None)
        probe.outputs = {5: state, 6: dict(state, name='DP-2', ready=False)}
        probe.powers = {9: state}
        probe.dispatch(4, 0, struct.pack('=I', time.CLOCK_MONOTONIC))
        return probe

    def test_frame_latency_uses_presentation_time_not_delivery_time(self):
        probe = self.frame_probe()
        for start_ms, delay_ms, flags in [(0, 7, 4), (250, 125, 0)]:
            start = 10 + start_ms / 1000
            with patch('time.monotonic', return_value=start), patch('time.monotonic_ns', return_value=int(start*1e9)), \
                    patch('time.clock_gettime', return_value=start+3):
                probe.submit()
                probe.submit()
            feedback, = probe.pending
            probe.dispatch(feedback, 0, struct.pack('=I', 5))
            shown = struct.pack('=7I', 0, 10, (start_ms+delay_ms)*10**6, 0, 0, 0, flags)
            with patch('time.monotonic_ns', return_value=10_500_000_000), patch('time.clock_gettime', return_value=13.5):
                probe.dispatch(feedback, 1, shown)
        self.assertEqual(probe.collect(), {'DP-1': dict(count=2, hw_count=1, latency_ms=125, gap_ms=368)})
        self.assertEqual(probe.collect(), {})

    def test_frame_discard_dpms_and_wrong_output_clear_gap(self):
        for reason in ('discard', 'dpms', 'other-output'):
            with self.subTest(reason=reason):
                probe = self.frame_probe()
                state = probe.outputs[5]
                state.update(pending=True, last=9_000_000_000)
                probe.pending[21] = (state, 10_000_000_000, 0)
                if reason == 'dpms':
                    probe.dispatch(9, 0, struct.pack('=I', 0))
                    self.assertFalse(state['on'])
                    probe.dispatch(9, 0, struct.pack('=I', 1))
                    self.assertTrue(state['on'])
                if reason == 'other-output':
                    probe.dispatch(21, 0, struct.pack('=I', 6))
                with patch('time.monotonic_ns', return_value=11*10**9), patch('time.clock_gettime', return_value=11):
                    if reason == 'discard':
                        probe.dispatch(21, 2, b'')
                    else:
                        probe.dispatch(21, 1, struct.pack('=7I', 0, 10, 500_000_000, 0, 0, 0, 4))
                self.assertFalse(probe.pending)
                self.assertFalse(state['pending'])
                self.assertIsNone(state['last'])
                self.assertEqual(probe.collect(), {})

    def test_frame_rejects_suspend_and_invalid_time(self):
        for boot, shown in [(50, 10), (11, 9), (11, 12)]:
            with self.subTest(boot=boot, shown=shown):
                probe = self.frame_probe()
                state = probe.outputs[5]
                state.update(pending=True, last=8_000_000_000)
                probe.pending[21] = (state, 10_000_000_000, 0)
                with patch('time.monotonic_ns', return_value=11*10**9), patch('time.clock_gettime', return_value=boot):
                    probe.dispatch(21, 1, struct.pack('=7I', 0, shown, 0, 0, 0, 0, 4))
                self.assertIsNone(state['last'])
                self.assertFalse(state['pending'])
                self.assertEqual(probe.collect(), {})

    def test_frame_probe_lost_feedback_and_opt_out(self):
        probe = self.frame_probe()
        st = probe.outputs[5]
        st.update(on=False, pending=True)
        probe.pending[21] = (st, 1, 0)
        with patch('time.monotonic_ns', return_value=31_000_000_000):
            probe.submit()
            st['on'] = True
            with self.assertRaises(OSError):
                probe.submit()
        self.assertEqual(probe.collect(), {})
        with patch.dict(os.environ, FREEZE_WATCH_FRAMES='0'), patch('threading.Thread') as thread:
            self.assertEqual(self.watch['start_frames']().state, 'disabled')
            thread.assert_not_called()

    def test_frame_packet_handles_partial_reads_and_invalid_sizes(self):
        probe = self.frame_probe()
        first = struct.pack('=III', 21, 12 << 16, 5)
        second = struct.pack('=II', 21, (8 << 16) | 2)
        probe.data = first[:3]
        probe.sock.recv.side_effect = [first[3:9], first[9:]+second, b'']
        self.assertEqual(probe.packet(), (21, 0, first[8:]))
        self.assertEqual(probe.packet(), (21, 2, b''))
        with self.assertRaises(OSError):
            probe.packet()
        for length in (4, 9):
            probe.data = struct.pack('=II', 21, length << 16)
            with self.assertRaises(ValueError):
                probe.packet()


    def test_device_samples_only_real_disks_and_direct_groups(self):
        block, proc, cg = (self.home / name for name in ('block', 'proc', 'cg'))
        self.scope.update(DEV_BLOCK=block, DEV_PROC=proc, DEV_CGROUP=cg)
        for name, dev in [('sda', '8:0'), ('sda1', '8:1'), ('nvme0n1', '259:0'),
                          ('nvme0n1p2', '259:2'), ('zram0', '253:0'), ('loop0', '7:0')]:
            path = block / name
            path.mkdir(parents=True)
            (path / 'dev').write_text(dev)
            (path / 'diskseq').write_text('21')
            (path / 'stat').write_text('0 0 4 0 0 0 2 0 0 3 0')
        tasks = {}
        for pid, group in [(1, 'secret'), (2, 'secret/leaf'), (3, 'secret/leaf'),
                           (4, 'secret/leaf'), (5, 'secret/leaf'), (6, 'uncovered')]:
            path = proc / str(pid)
            path.mkdir(parents=True)
            (path / 'cgroup').write_text('0::/' + group + '\n')
            (path / 'stat').write_text(f'{pid} (prefix ) test) ' + '0 ' * 19 + str(pid))
            tasks[pid, pid] = (f'pid{pid}', 1, 0, 0)
        for name, members, children in [('secret', '1', 1), ('secret/leaf', '2 3 4 5 7', 0),
                                         ('uncovered', '6', 0)]:
            path = cg / name
            path.mkdir(parents=True)
            (path / 'cgroup.stat').write_text(f'nr_descendants {children}\n')
            (path / 'cgroup.procs').write_text(members)
            if name != 'uncovered':
                (path / 'io.stat').write_text('8:0 rbytes=50 wbytes=20\n253:0 rbytes=16 wbytes=0')
        snap, delta = self.watch['device_snapshot'], self.watch['device_delta']
        before = snap(tasks)
        (block / 'sda/stat').write_text('0 0 12 0 0 0 4 0 0 6 0')
        for path in (cg / 'secret', cg / 'secret/leaf'):
            (path / 'io.stat').write_text('8:0 wbytes=60 rbytes=90\n259:0 rbytes=123 wbytes=0')
        tasks[5, 5] = ('pid5', 50, 0, 0)
        tasks[4, 4] = ('pid4', 9, 0, 0)
        data = delta(before, snap(tasks))
        self.assertEqual(set(data['devices']), {'sda', 'nvme0n1'})
        self.assertEqual(data['devices']['sda'], dict(read_bytes=4096, write_bytes=1024, busy_ms=3))
        self.assertEqual(data['covered'], 4)
        self.assertEqual(data['apps'], [dict(device='sda', pid=2, name='pid2', members=5,
                                              read_bytes=40, write_bytes=40,
                                              peers=[dict(pid=5, name='pid5'), dict(pid=4, name='pid4')])])
        self.assertNotIn('secret', json.dumps(data))
        (proc / '2/stat').write_text('2 (reused) ' + '0 ' * 19 + '10000')
        self.assertEqual(delta(before, snap(tasks))['covered'], 3)
        (block / 'sda/diskseq').write_text('22')
        data = delta(before, snap(tasks))
        self.assertNotIn('sda', data['devices'])
        self.assertEqual(data['apps'], [])

    def test_device_resets_reuse_and_rank_caps(self):
        delta = self.watch['device_delta']
        def snapshot(disk_read, group_read, ticks):
            disks = {'8:0': (('sda', 7), disk_read, 10, 30)}
            groups = {pid: ({pid}, {(pid, ticks): ('app', 1, 0, 0)},
                            {'8:0': (group_read * pid, 100)})
                      for pid in range(1, 10)}
            return disks, groups
        before = snapshot(80, 10, 1)
        self.assertEqual(delta(before, snapshot(79, 20, 1))['devices'], {})
        self.assertEqual(delta(before, snapshot(90, 4, 1))['apps'], [])
        self.assertEqual(delta(before, snapshot(90, 20, 2))['apps'], [])
        data = delta(before, snapshot(100, 20, 1))
        self.assertEqual([x['pid'] for x in data['apps']], [9, 8])
        self.assertEqual(delta(({}, {}), ({}, {})), dict(devices={}, apps=[], covered=0))

    def test_user_group_is_labelled_even_when_device_stats_are_delayed(self):
        frame = dict(covered=3, total=4,
                     devices={'nvme0n1': dict(read_bytes=0, write_bytes=0, busy_ms=0)},
                     apps=[dict(device='nvme0n1', name='main', pid=1, members=3, read_bytes=4096,
                                write_bytes=0, peers=[dict(name='helper', pid=2)])])
        with patch('sys.stdout', new_callable=io.StringIO) as out:
            self.watch['print_devices'](frame, 'sda')
            self.assertIn('nvme0n1', out.getvalue())
            self.assertIn('Группа из 3 · main (1), helper (2)', out.getvalue())
            self.assertIn('4.0 КиБ', out.getvalue())


class Install(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.home/'config'
        self.enterContext(patch.dict(os.environ, XDG_CONFIG_HOME=str(self.config)))
        self.run = self.enterContext(patch('subprocess.run'))
        self.manage = runpy.run_path(str(ROOT/'manage.py'))['manage']
        self.binary = self.home/'.local/bin/freeze-watch'

    def test_plan_install_check_repeat_and_remove(self):
        self.assertEqual(self.manage('plan', self.home), 0)
        self.assertFalse(any(self.home.iterdir()))
        self.assertEqual(self.manage('install', self.home), 0)
        self.assertTrue(os.access(self.binary, os.X_OK))
        unit = self.config/'systemd/user/freeze-watch.service'
        self.assertEqual(unit.read_bytes(), (ROOT/'freeze-watch.service').read_bytes())
        stamp = self.binary.stat().st_mtime_ns
        self.assertEqual(self.manage('install', self.home), 0)
        self.assertEqual(self.binary.stat().st_mtime_ns, stamp)
        self.assertEqual(self.manage('check', self.home), 0)
        report = self.home/'.local/state/freeze-watch/event-0.json'
        report.write_text('{}')
        self.assertEqual(self.manage('remove', self.home), 0)
        self.assertFalse(unit.exists() or self.binary.exists())
        self.assertTrue(report.exists())

    def test_local_changes_and_symlinks_are_untouched(self):
        self.binary.parent.mkdir(parents=True)
        self.binary.write_text('custom')
        for action in ('install', 'remove'):
            with self.assertRaises(SystemExit):
                self.manage(action, self.home)
        self.assertEqual(self.binary.read_text(), 'custom')
        self.binary.unlink()
        self.binary.symlink_to(ROOT/'freeze-watch')
        with self.assertRaises(SystemExit):
            self.manage('install', self.home)
        self.run.assert_not_called()

    def test_invalid_unit_rolls_back_new_files(self):
        self.run.side_effect = subprocess.CalledProcessError(1, 'verify')
        with self.assertRaises(subprocess.CalledProcessError):
            self.manage('install', self.home)
        self.assertFalse(self.binary.exists())
        self.assertFalse((self.config/'systemd/user/freeze-watch.service').exists())
