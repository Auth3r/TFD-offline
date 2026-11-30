"""Optional current-client images, decoded on demand for one GM window."""
from collections import OrderedDict
from io import BytesIO
import json
import logging
from zipfile import ZipFile
from PIL import Image, ImageDraw, ImageTk
from build_info import CLIENT_SHA256
from runtime_content import asset_bytes


class GMImages:
    CACHE_LIMIT = 96

    def __init__(self, master):
        self.master = master
        self._pack = None
        self._loaded = False
        self._items = {}
        self._cache = OrderedDict()

    def _load(self):
        if self._loaded:
            return
        self._loaded = True
        pack = None
        try:
            pack = ZipFile(BytesIO(asset_bytes('assets/gm-images.zip')))
            manifest = json.loads(pack.read('manifest.json'))
            if manifest.get('version') != 1 or manifest.get('client_sha256') != CLIENT_SHA256:
                raise ValueError('GM image pack does not match the client catalog')
            self._items = manifest['items']
            self._pack = pack
        except Exception as error:
            # Optional artwork must never make save management unavailable.
            if pack is not None:
                pack.close()
            logging.getLogger(__name__).warning('GM images unavailable: %s', type(error).__name__)

    def has(self, kind, tid):
        self._load()
        return f'{kind}:{tid}' in self._items

    def photo(self, kind, tid, size=(28, 28)):
        self._load()
        name = self._items.get(f'{kind}:{tid}')
        key = (name, size)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        canvas = Image.new('RGBA', size, '#edf5f1')
        source = None
        if name and self._pack is not None:
            try:
                with Image.open(BytesIO(self._pack.read(name))) as image:
                    source = image.convert('RGBA')
            except Exception as error:
                self._items.pop(f'{kind}:{tid}', None)
                logging.getLogger(__name__).warning('GM icon unavailable: %s', type(error).__name__)
        if source is not None:
            source.thumbnail((max(1,size[0]-4), max(1,size[1]-4)), Image.Resampling.LANCZOS)
            canvas.alpha_composite(source, ((size[0]-source.width)//2, (size[1]-source.height)//2))
        else:
            x,y=size[0]//2,size[1]//2
            ImageDraw.Draw(canvas).line((x-4,y,x+4,y),fill='#a3bdb3',width=2)
        photo = ImageTk.PhotoImage(canvas, master=self.master)
        self._cache[key] = photo
        while len(self._cache) > self.CACHE_LIMIT:
            self._cache.popitem(last=False)
        return photo

    def close(self):
        self._cache.clear()
        self._items.clear()
        if self._pack is not None:
            self._pack.close()
            self._pack = None
