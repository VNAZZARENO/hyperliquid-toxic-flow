"""init: contracts and candle check | collect: recorder in the foreground | fetch: public archive | analyze: archive test, live test, checks | viz: page, clip, poster | report: summary in the terminal"""
import subprocess, sys, tempfile

STEPS = {
    'init': [['-m', 'analysis.universe'], ['-m', 'analysis.verify_side']],
    'collect': [['collector.py']],
    'fetch': [['-m', 'analysis.archive'], ['-m', 'analysis.crosscheck']],
    'analyze': [['-m', 'pytest', '-q', 'tests'], ['-m', 'analysis.run', 'orders', 'pairs', 'pool'], ['-m', 'analysis.paths'], ['-m', 'analysis.describe'], ['-m', 'analysis.recheck'], ['-m', 'analysis.live'], ['-m', 'analysis.verdict']],
    'live': [['-m', 'analysis.live'], ['-m', 'analysis.verdict']],
    'viz': [['-m', 'visualization.payload'], ['-m', 'visualization.build'], ['-m', 'visualization.render', 'clip', tempfile.gettempdir()+'/toxic_flow_frames']],
    'report': [['-m', 'analysis.verdict']],
}

if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in STEPS:
        raise SystemExit(f'usage: python3 main.py {" | ".join(STEPS)}\n{__doc__}')
    for a in STEPS[sys.argv[1]]:
        subprocess.run([sys.executable, *a], check=True)
