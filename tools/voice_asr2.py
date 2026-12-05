# -*- coding: utf-8 -*-
r"""음성 «파일»(롬 0x1330478 색인 표 466칸, 게임 번호 = 0x1001263C 인자 = RAM 0x800427F4) 단위 받아쓰기 + 시각
  파일 하나 = 재생 함수가 통째로 흘려 보내는 단위 → ffmpeg 로 파일 바이트 전체를 풀어(조각 머리는 건너뜀) 문장 시각을 얻는다
  1차 받아쓰기(voice_asr.tsv)에서 말소리가 있던 조각이 든 파일만 (환각·무음 제외)
  결과 work/asr/voice_files.json  {번호: {sec, segs:[[시작, 끝, 글]...]}}  — 이어 돌리면 끝난 번호 건너뜀
  C:\claude\utils\whisper-venv\Scripts\python.exe tools/voice_asr2.py"""
import bisect, json, os, re, struct, subprocess, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FF = r'C:\claude\utils\ffmpeg-9.0.1-essentials_build\bin\ffmpeg.exe'
ROM = "C:/claude/roms/n64/Conker's Bad Fur Day (USA).z64"
TABLE = 0x1330478
OUT = os.path.join(ROOT, 'work', 'asr', 'voice_files.json')
HALL = re.compile(r'thank(s| you) for watching|subscribe|^thank you\.?$|^you\.?$|^bye\.?$', re.I)


def decode(b):
    p = subprocess.run([FF, '-v', 'error', '-f', 'mp3', '-i', 'pipe:0', '-ac', '1', '-ar', '16000', '-f', 's16le', 'pipe:1'],
                       input=b, capture_output=True)
    return np.frombuffer(p.stdout, '<i2').astype(np.float32) / 32768


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    from faster_whisper import WhisperModel
    rom = open(ROM, 'rb').read()
    S = json.load(open(os.path.join(ROOT, 'work', 'mp3_streams.json'))); st = [s for s, l, n in S]
    rows = [l.rstrip('\n').split('\t') for l in open(os.path.join(ROOT, 'work', 'asr', 'voice_asr.tsv'), encoding='utf-8')][1:]
    speech = {i for i, r in enumerate(rows) if r[4].strip() and not HALL.search(r[4]) and float(r[5] or 1) <= 0.6}
    done = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
    m = WhisperModel('large-v3', device='cuda', compute_type='float16')
    for k in range(462):
        if str(k) in done:
            continue
        o, sz = struct.unpack_from('>II', rom, TABLE + k * 8)
        a = TABLE + o; b = a + (sz & 0x7FFFFFFF)
        i0, i1 = bisect.bisect_left(st, a), bisect.bisect_left(st, b)
        if o == 0 or not any(i in speech for i in range(i0, i1)):
            continue
        au = decode(rom[a:b]); sec = len(au) / 16000
        segs, _ = m.transcribe(au, language='en', beam_size=5, condition_on_previous_text=False, vad_filter=False)
        out = [[round(x.start, 2), round(x.end, 2), x.text.strip()] for x in segs if x.no_speech_prob < 0.7]
        done[str(k)] = {'sec': round(sec, 2), 'streams': i1 - i0, 'segs': out}
        json.dump(done, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        print(k, '%.1fs' % sec, len(out), flush=True)
    print('끝', len(done))


if __name__ == '__main__':
    main()
