# -*- coding: utf-8 -*-
r"""배포 묶음 두 개 (2026-12-05, 하스피 «배포패치 갱신하고 모드도 배포형식으로»)
  dist/ConkerN64_KR_v0.9/         N64 롬 패치 (xdelta + xdelta.exe + readme.txt + 패치적용.bat) → .zip
  dist/ConkerN64_KR_Recomp_v0.9/  리컴프(Conker's Bad Fur Day: Reloaded) 모드 (nrm + 썽크 고침 dll + readme.txt) → .zip

  python tools/build_wan.py && python tools/n64crc.py work/conker_wan.z64      # N64 롬
  python tools/build_recomp.py && sh recomp/mod/build.sh                         # 모드
  python tools/make_dist.py

규칙: 해시는 MD5 대문자 · 패치md5 = 디코드 검증한 결과 롬 md5 · 한국어 문서 CP949(CRLF) · 버전 v0.9 · bat if 블록 안 echo 괄호 금지.
"""
import hashlib, os, shutil, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import project

VER = 'v0.9'                     # N64 롬 패치 (12-05 0.91 로 했다가 하스피 «이전이 0.8 이라 0.9 로 되돌려»)
VER_R = 'v0.9'                   # 리컴프 모드
NAME = "Conker's Bad Fur Day (USA).z64"
SRC_MD5 = '00e2920665f2329b95797a7eaabc2390'
OUT = os.path.join(ROOT, 'work', 'conker_wan.z64')
PKG = 'ConkerN64_KR_' + VER
PKG_R = 'ConkerN64_KR_Recomp_' + VER_R
DIST = os.path.join(ROOT, 'dist')
PATCH = PKG + '.xdelta'
MODBIN = os.path.join(ROOT, 'recomp', 'mod', 'bin')
MOD_FILES = ['conker_korean.nrm', 'conker_korean_fix.dll']
XDELTA = r'C:\claude\utils\xdelta.exe'


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return h.hexdigest()


README = """{name} 에 패치하시면 됩니다.

원본md5 : {src}
패치md5 : {dst}

입니다


Conker's Bad Fur Day (N64 북미판) 한글 패치 {ver}
============================================================

[ 적용 방법 ]

1. 원본 {name} 을 이 패치 묶음과 한 폴더에 둡니다.
   (.z64 빅엔디언 · .n64/.v64 는 먼저 .z64 로 바꿔 주세요)
2. 「패치적용.bat」 을 실행합니다.
   원본 MD5 를 먼저 확인하고, 끝난 뒤 결과 MD5 까지 검사합니다. 원본은 .bak 으로 남겨 둡니다.

직접 적용하려면:
  xdelta.exe -d -s "{name}" "{patch}" "결과 파일.z64"


[ 꼭 필요한 것 ]

■ 확장팩(메모리 8MB)이 필요합니다. 한글 글꼴을 확장 메모리에 올립니다.
  에뮬레이터는 확장팩(8MB)을 켜 주세요.


[ 바뀌는 것 ]

■ 대사 말풍선·컷신 자막 (완성형 한글)
■ 메인 메뉴·옵션·일시정지 메뉴·챕터 장면 이름·도움말
■ 자막이 없던 음성 대사 일부(오프닝 독백 등)에 자막 추가


[ 알려진 사항 ]

■ 엔딩 스태프 롤은 원문 그대로입니다.
■ 디버그용 문자열 일부는 번역하지 않았습니다.


[ PC 리컴프판 ]

PC 리컴프판(Conker's Bad Fur Day: Reloaded)은 롬 패치가 아니라 모드로 따로 배포합니다
({pkg_r}.zip).
"""

README_R = """Conker's Bad Fur Day 리컴프판 한글 모드 {ver}
============================================================

만든 사람 : hospi

PC 리컴프판 Conker's Bad Fur Day: Reloaded(v1.4.8 에서 만듦)용 한글 모드입니다.
리컴프판은 원본 롬을 그대로 실행하므로 롬 패치가 아니라 모드로 넣습니다.
게임 롬은 원본 북미판({name}, md5 {src})을 그대로 쓰면 됩니다.


[ 설치 방법 ]

1. 아래 두 파일을 함께
   %LOCALAPPDATA%\\ConkerBFDReloaded\\mods\\
   폴더에 넣습니다. (mods 폴더가 없으면 만들어 주세요)
     conker_korean.nrm       한글 모드
     conker_korean_fix.dll   Reloaded 실행 파일에서 모드 함수 교체가 옆 함수를 망가뜨리는 문제를
                             게임 시작 때 바로잡는 파일 (없으면 모드가 켜지지 않습니다)
2. 게임을 켜고 Mods 메뉴에서 「Korean Translation (한글 패치)」 를 켭니다.

모드 md5 : {nrm}
dll  md5 : {dll}


[ 바뀌는 것 ]

■ 대사 말풍선·컷신 자막 (완성형 한글)
■ 메인 메뉴·옵션·일시정지 메뉴·챕터 장면 이름·도움말
■ 자막이 없던 음성 대사 일부(오프닝 독백 등)에 자막 추가


[ 알려진 사항 ]

■ 설정의 멀티플레이 「Multiplayer Characters」 를 16 으로 하지 마세요.
  16 은 게임 메모리 위쪽 4MB 를 쓰는데, 한글 글꼴도 그 자리에 있어 글자가 깨질 수 있습니다.
■ 엔딩 스태프 롤은 원문 그대로입니다.
"""

BAT = r"""@echo off
setlocal
set NAME={name}
set PATCH={patch}
set SRCMD5={src}
set DSTMD5={dst}

echo.
echo  ==============================================
echo    Conker's Bad Fur Day ^(N64 USA^) Korean Patch {ver}
echo  ==============================================
echo.

if not exist "%NAME%" (
  echo  [!] "%NAME%" 파일이 이 폴더에 없습니다.
  echo      원본 .z64 와 같은 폴더에 두고 실행하세요.
  goto END
)
if not exist "%~dp0xdelta.exe" (
  echo  [!] xdelta.exe 가 없습니다. 패치 묶음을 그대로 풀고 실행하세요.
  goto END
)

echo  [1/3] 원본 검사 중...
set HASH=
for /f "skip=1 tokens=* delims=" %%H in ('certutil -hashfile "%NAME%" MD5') do (
  if not defined HASH set HASH=%%H
)
set HASH=%HASH: =%

if /I "%HASH%"=="%DSTMD5%" (
  echo.
  echo  [!] 이미 이 버전의 한글 패치가 적용된 파일입니다.
  goto END
)
if /I not "%HASH%"=="%SRCMD5%" (
  echo.
  echo  [!] 원본 MD5 가 다릅니다. 패치하지 않고 중단합니다.
  echo      필요 : %SRCMD5%
  echo      현재 : %HASH%
  goto END
)

echo  [2/3] 패치 적용 중...
"%~dp0xdelta.exe" -d -f -s "%NAME%" "%~dp0%PATCH%" "%NAME%.kr"
if errorlevel 1 (
  echo  [!] 패치에 실패했습니다.
  if exist "%NAME%.kr" del "%NAME%.kr"
  goto END
)

echo  [3/3] 결과 검사 중...
set HASH2=
for /f "skip=1 tokens=* delims=" %%H in ('certutil -hashfile "%NAME%.kr" MD5') do (
  if not defined HASH2 set HASH2=%%H
)
set HASH2=%HASH2: =%

if /I not "%HASH2%"=="%DSTMD5%" (
  echo  [!] 결과 MD5 가 다릅니다. 원본은 그대로 두고 중단합니다.
  del "%NAME%.kr"
  goto END
)

move /y "%NAME%" "%NAME%.bak" >nul
move /y "%NAME%.kr" "%NAME%" >nul
echo.
echo  [OK] 한글 패치 완료. 원본은 "%NAME%.bak" 으로 남겨 두었습니다.

:END
echo.
pause
endlocal
"""


def write_cp949(path, text):
    with open(path, 'wb') as f:
        f.write(text.replace('\r\n', '\n').replace('\n', '\r\n').encode('cp949'))


def zipdir(d, out):
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(d)):
            z.write(os.path.join(d, f), os.path.join(os.path.basename(d), f))


def fresh(d):
    if os.path.exists(d):
        shutil.rmtree(d)
    os.makedirs(d)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    src = project.resolve_rom_path()
    src_md5, dst_md5 = md5(src), md5(OUT)
    assert src_md5 == SRC_MD5, src_md5
    # --- N64 ---
    d = os.path.join(DIST, PKG); fresh(d)
    patch = os.path.join(d, PATCH)
    subprocess.check_call([XDELTA, '-f', '-e', '-9', '-s', src, OUT, patch])
    tmp = tempfile.mkdtemp()
    try:
        dec = os.path.join(tmp, 'dec.z64')
        subprocess.check_call([XDELTA, '-d', '-f', '-s', src, patch, dec])
        dec_md5 = md5(dec)
    finally:
        shutil.rmtree(tmp)
    assert dec_md5 == dst_md5, '디코드 검증 실패'
    assert dec_md5 != md5(patch)
    shutil.copy(XDELTA, d)
    kw = dict(name=NAME, patch=PATCH, src=src_md5.upper(), dst=dec_md5.upper(), ver=VER, pkg_r=PKG_R)
    write_cp949(os.path.join(d, 'readme.txt'), README.format(**kw))
    write_cp949(os.path.join(d, '패치적용.bat'), BAT.format(**kw))
    zipdir(d, d + '.zip')
    # --- 리컴프 모드 ---
    r = os.path.join(DIST, PKG_R); fresh(r)
    for f in MOD_FILES:
        shutil.copy(os.path.join(MODBIN, f), r)
    write_cp949(os.path.join(r, 'readme.txt'), README_R.format(
        ver=VER_R, name=NAME, src=src_md5.upper(),
        nrm=md5(os.path.join(r, MOD_FILES[0])).upper(), dll=md5(os.path.join(r, MOD_FILES[1])).upper()))
    zipdir(r, r + '.zip')
    # 검산: readme 에 적힌 패치md5 == 디코드 결과
    txt = open(os.path.join(d, 'readme.txt'), 'rb').read().decode('cp949')
    assert '패치md5 : ' + dec_md5.upper() in txt
    for z in (d + '.zip', r + '.zip'):
        print(z, os.path.getsize(z), md5(z).upper())
    print('원본', src_md5.upper(), '→ 패치', dec_md5.upper(), '· xdelta', os.path.getsize(patch))


if __name__ == '__main__':
    main()
