"""Local diagnostics. Never show exception strings, remote data or filesystem paths."""
import http.client
import json
import socket
import ssl
import tempfile
from pathlib import Path


def preflight(folder):
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as directory:
        tmp=Path(directory)/'temporary'
        for ext in ('json','html'):
            end=tmp.with_suffix('.'+ext)
            tmp.write_text('ok',encoding='utf8')
            tmp.replace(end)
            if end.read_bytes()!=b'ok':
                raise OSError


# The code is deliberately independent of the contents of the exception.
def explain(err,stage):
    kinds=[
        (ssl.SSLCertVerificationError,'CERT　证书校验失败，请检查系统时间和网络。'),
        (ssl.SSLError,'TLS　安全连接未完成。'),
        (socket.gaierror,'DNS　域名解析失败。'),
        (TimeoutError,'TIMEOUT　等待超时。'),
        (ConnectionError,'CONNECT　连接中断或被拒绝。'),
        (http.client.HTTPException,'HTTP　应答不完整或格式异常。'),
        (PermissionError,'ACCESS　无权读写或文件被占用。'),
        (FileExistsError,'PATH　目录名称被文件占用。'),
        (FileNotFoundError,'MISSING　缺少本机文件或目录。'),
        (OSError,'IO　系统读写或网络异常。'),
        (json.JSONDecodeError,'JSON　未读到完整 JSON。'),
        (UnicodeError,'ENCODING　数据编码异常。'),
        ((ValueError,KeyError,TypeError,IndexError,StopIteration),'DATA　数据格式、版本或时间窗不符。'),
        (MemoryError,'MEMORY　内存不足。'),
        (ImportError,'MODULE　程序文件缺失，请重新完整解压。')]
    detail=next((content for cls,content in kinds if isinstance(err,cls)),'LOCAL　运行中断。')
    where=''
    tb=err.__traceback__
    while tb:
        module=tb.tb_frame.f_globals.get('__name__','')
        if module in ('collector','observe314','core314','speed314','trace314','profit314','market314','bundle314',
                      'depthcheck314','report314','health314','window314','prepare314','__main__'):
            where='　'+('window314' if module=='__main__' else module)+' L'+str(tb.tb_lineno)
        tb=tb.tb_next
    return stage+' · '+detail+where


def stage_for(message):
    for word,stage in [('预搜','材料预搜'),('补查','材料补查'),('排除本人','排除本人买单'),
                       ('买单','买单核验'),('逐件','逐件核验'),('去重','计算配方'),
                       ('配比','扩展计算'),('已保存','轮间等待')]:
        if word in message:
            return stage
    return '同步核验'
