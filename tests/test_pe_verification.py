import struct
import pytest
from scripts.verify_pe import inspect_pe


def test_pe_verifier_rejects_non_executable(tmp_path):
    bad = tmp_path / 'fake.exe'
    bad.write_bytes(b'not-an-executable' * 10000)
    with pytest.raises(ValueError,match='MZ'):
        inspect_pe(bad)


def test_pe_verifier_rejects_wrong_machine(tmp_path):
    exe = tmp_path / 'wrong.exe'
    data=bytearray(200_000)
    data[:2]=b'MZ'
    struct.pack_into('<I',data,0x3c,128)
    data[128:132]=b'PE\x00\x00'
    struct.pack_into('<H',data,132,0x14c)
    exe.write_bytes(data)
    with pytest.raises(ValueError,match='x64'):
        inspect_pe(exe)