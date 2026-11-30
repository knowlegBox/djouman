"""Clé API dans le Gestionnaire d'identifiants Windows, jamais dans le JSON."""
import ctypes
from ctypes import wintypes
import hashlib
import sys
from config.settings import DATA_DIR


class CredentialVault:
    def __init__(self, provider='openai', base_url=None):
        self.provider = provider
        namespace = 'OpenAI' if provider == 'openai' else provider
        self.target = 'Djouman/' + namespace + '/' + hashlib.sha256(str(DATA_DIR).encode()).hexdigest()[:16]
        if base_url:
            self.target += '/' + hashlib.sha256(base_url.rstrip('/').encode()).hexdigest()[:16]

    def _api(self):
        if sys.platform != 'win32':
            raise RuntimeError('Le coffre sécurisé est disponible uniquement sous Windows pour cette version')
        class Credential(ctypes.Structure):
            _fields_ = [('Flags', wintypes.DWORD), ('Type', wintypes.DWORD), ('TargetName', wintypes.LPWSTR),
                ('Comment', wintypes.LPWSTR), ('LastWritten', wintypes.FILETIME), ('CredentialBlobSize', wintypes.DWORD),
                ('CredentialBlob', ctypes.POINTER(ctypes.c_ubyte)), ('Persist', wintypes.DWORD),
                ('AttributeCount', wintypes.DWORD), ('Attributes', ctypes.c_void_p),
                ('TargetAlias', wintypes.LPWSTR), ('UserName', wintypes.LPWSTR)]
        api = ctypes.WinDLL('advapi32', use_last_error=True)
        api.CredWriteW.argtypes = [ctypes.POINTER(Credential), wintypes.DWORD]
        api.CredWriteW.restype = wintypes.BOOL
        api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(Credential))]
        api.CredReadW.restype = wintypes.BOOL
        api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        api.CredDeleteW.restype = wintypes.BOOL
        api.CredFree.argtypes = [ctypes.c_void_p]
        return api, Credential

    def get(self):
        api, structure = self._api()
        pointer = ctypes.POINTER(structure)()
        if not api.CredReadW(self.target, 1, 0, ctypes.byref(pointer)):
            if ctypes.get_last_error() == 1168:
                return None
            raise RuntimeError('Le coffre Windows est inaccessible')
        try:
            return ctypes.string_at(pointer.contents.CredentialBlob, pointer.contents.CredentialBlobSize).decode('utf-8')
        finally:
            api.CredFree(pointer)

    def set(self, key):
        if not isinstance(key, str) or not key.strip() or len(key) > 2048 or any(ch.isspace() for ch in key):
            raise ValueError('Clé API invalide')
        api, structure = self._api()
        blob = key.encode('utf-8')
        buffer = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        record = structure(Type=1, TargetName=self.target, CredentialBlobSize=len(blob),
                           CredentialBlob=buffer, Persist=2, UserName=self.provider)
        if not api.CredWriteW(ctypes.byref(record), 0):
            raise RuntimeError('La clé n’a pas pu être enregistrée dans le coffre Windows')

    def delete(self):
        api, _ = self._api()
        if not api.CredDeleteW(self.target, 1, 0) and ctypes.get_last_error() != 1168:
            raise RuntimeError('La clé n’a pas pu être supprimée du coffre Windows')
