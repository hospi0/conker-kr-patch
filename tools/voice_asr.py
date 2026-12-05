# -*- coding: utf-8 -*-
r"""MP3 뱅크 음성 전부 받아쓰기 (2026-12-05, 하스피 «자막 없는 음성 대사에 자막 훅» 준비)
  조각 = work/mp3_streams.json (롬 0x1330000~0x29AF000, 9 B 머리 «4C 3A 01 …» 뒤 MPEG-2 L3 프레임 사슬)
  ffmpeg 로 16 kHz 모노로 풀어 faster_whisper large-v3(영어, VAD 끔 — 짧은 외침 버림 방지)
  결과 work/asr/voice_asr.tsv (번호·롬·프레임·길이·글·무음·확신) — 이어 돌리면 끝난 번호는 건너뜀
  C:\claude\utils\whisper-venv\Scripts\python.exe tools/voice_asr.py"""
import json, os, subprocess, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = r'C:\claude\utils\ffmpeg-9.0.1-essentials_build\bin\ffmpeg.exe'
ROM = "C:/claude/roms/n64/Conker's Bad Fur Day (USA).z64"
OUT = os.path.join(ROOT, 'work', 'asr', 'voice_asr.tsv')


def decode(b):
    p = subprocess.run([FF, '-v', 'error', '-f', 'mp3', '-i', 'pipe:0', '-ac', '1', '-ar', '16000', '-f', 's16le', 'pipe:1'],
                       input=b, capture_output=True)
    return np.frombuffer(p.stdout, '<i2').astype(np.float32) / 32768


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    from faster_whisper import WhisperModel
    rom = open(ROM, 'rb').read()
    S = json.load(open(os.path.join(ROOT, 'work', 'mp3_streams.json')))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    done = set()
    if os.path.exists(OUT):
        done = {int(l.split('\t')[0]) for l in open(OUT, encoding='utf-8') if l[:1].isdigit()}
    else:
        open(OUT, 'w', encoding='utf-8').write('no\trom\tframes\tsec\ttext\tno_speech\tlogprob\n')
    m = WhisperModel('large-v3', device='cuda', compute_type='float16')
    f = open(OUT, 'a', encoding='utf-8')
    for k, (s, l, n) in enumerate(S):
        if k in done:
            continue
        a = decode(rom[s:s + l]); sec = len(a) / 16000
        if sec < 0.15:
            f.write('%d\t0x%07X\t%d\t%.2f\t\t\t\n' % (k, s, n, sec)); continue
        segs, _ = m.transcribe(a, language='en', beam_size=5, condition_on_previous_text=False, vad_filter=False)
        segs = list(segs)
        t = ' '.join(x.text.strip() for x in segs).replace('\t', ' ')
        ns = max((x.no_speech_prob for x in segs), default=1); lp = min((x.avg_logprob for x in segs), default=0)
        f.write('%d\t0x%07X\t%d\t%.2f\t%s\t%.3f\t%.3f\n' % (k, s, n, sec, t, ns, lp)); f.flush()
        if k % 200 == 0:
            print(k, len(S), flush=True)
    print('끝', len(S))


if __name__ == '__main__':
    main()
