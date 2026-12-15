"""WP-WHITEBOARD-02 — IndexedDB-persistentie regressietest (headless).

Valideert de-Geheadcommitte `whiteboard/app/src/persistence.js` met
MiniRacer + in-memory mocks voor `indexedDB` en `localStorage`:

- WebStorageBackend CRUD + index;
- IndexedDbBackend CRUD, sync list()-index, rename/remove/current;
- migrateWebStorageDocuments: succes migreert én ruimt op, fout
  preserveert de bron;
- createPersistentBackend: IDB-pad + localStorage-fallback;
- DocumentStore: open/flush met async backend, storageInfo()
  origin_bytes/doc_bytes/last_save_error.

Echte IndexedDB/browser-dekking: `whiteboard/app/test/
storage-indexeddb-migration-test.js` (node) en de HTML-harnessen.
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PERSISTENCE = os.path.join(ROOT, "whiteboard/app/src/persistence.js")


def _load(path: str) -> str:
    src = open(path, encoding="utf-8").read()
    src = re.sub(r"^import\b[^;]*?from\s*['\"][^'\"]*['\"];?\s*\n",
                 "", src, flags=re.M | re.S)
    src = re.sub(r"^import\s*['\"][^'\"]*['\"];?\s*\n", "", src, flags=re.M)
    src = re.sub(r"^export\s+(?=(async\s+)?(function|class|const|let))",
                 "", src, flags=re.M)
    src = re.sub(r"^export\s*\{[^}]*\};?\s*$", "", src, flags=re.M | re.S)
    return src


MOCKS = r"""
// ---------- minimal localStorage ----------
var __ls = {};
var localStorage = {
  getItem: function(k){ return (k in __ls) ? __ls[k] : null; },
  setItem: function(k,v){ __ls[k] = String(v); },
  removeItem: function(k){ delete __ls[k]; },
  key: function(i){ return Object.keys(__ls)[i] || null; },
  get length(){ return Object.keys(__ls).length; },
  _dump: function(){ return __ls; },
  _clear: function(){ __ls = {}; },
};

// ---------- minimal IndexedDB ----------
// Voldoende voor persistence.js: open/upgradeneeded, objectStore
// get/put/getAll/delete, tx.oncomplete/onerror.
function __idbError(msg){ var e = new Error(msg); e.name='IDBError'; return e; }
var __idbSeq = 0;
function __makeStore(data){
  return {
    get: function(key){
      var r = { result: undefined };
      setTimeout(function(){ r.result = (key in data) ? data[key] : undefined; }, 0);
      return r;
    },
    put: function(val){
      var r = { result: val[keyOf(val)] };
      setTimeout(function(){ data[keyOf(val)] = val; }, 0);
      return r;
    },
    getAll: function(){
      var r = { result: undefined };
      setTimeout(function(){ r.result = Object.keys(data).map(function(k){return data[k];}); }, 0);
      return r;
    },
    delete: function(key){
      var r = { result: undefined };
      setTimeout(function(){ delete data[key]; }, 0);
      return r;
    },
  };
  function keyOf(v){ return v.document_id; }
}
var __idbDbs = {}; // name -> {version, stores:{name:{data:{}}}}
var indexedDB = {
  open: function(name, version){
    var req = { result: null, error: null, onsuccess: null, onerror: null, onupgradeneeded: null };
    setTimeout(function(){
      var db = __idbDbs[name];
      if (!db) {
        db = { version: version || 1, stores: {} };
        __idbDbs[name] = db;
        req.result = {
          objectStoreNames: { contains: function(n){ return !!db.stores[n]; } },
          createObjectStore: function(n, opts){ db.stores[n] = { data: {} }; },
          transaction: function(storeName, mode){
            var store = db.stores[storeName];
            if (!store) throw __idbError('store missing');
            var tx = { error: null, oncomplete: null, onerror: null, onabort: null };
            var os = __makeStore(store.data);
            tx.objectStore = function(){ return os; };
            // complete na de queued store-acties
            setTimeout(function(){ if (tx.oncomplete) tx.oncomplete(); }, 5);
            return tx;
          },
        };
        if (req.onupgradeneeded) req.onupgradeneeded();
      } else {
        req.result = {
          objectStoreNames: { contains: function(n){ return !!db.stores[n]; } },
          transaction: function(storeName, mode){
            var store = db.stores[storeName];
            var tx = { error: null, oncomplete: null, onerror: null, onabort: null };
            var os = __makeStore(store.data);
            tx.objectStore = function(){ return os; };
            setTimeout(function(){ if (tx.oncomplete) tx.oncomplete(); }, 5);
            return tx;
          },
        };
      }
      if (req.onsuccess) req.onsuccess();
    }, 0);
    return req;
  },
};

// ---------- WhiteboardDocument-stub (document.js niet nodig voor
// backend-/migratietests; DocumentStore gebruikt create/fromJSON/toJSON)
var __docSeq = 0;
var WhiteboardDocument = {
  create: function(name){
    var d = { document_id: 'doc-' + (++__docSeq), document_name: name || 'Naamloos',
              pages: [], modified_at: '', format: 'wbdoc',
              toJSON: function(){ var c = {}; for (var k in this) if (k !== 'toJSON') c[k] = this[k]; return c; } };
    return d;
  },
  fromJSON: function(o){
    var d = WhiteboardDocument.create(o.document_name || 'x');
    for (var k in o) d[k] = o[k];
    return d;
  },
};
"""


class TestIndexedDbBackend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from py_mini_racer import MiniRacer
        ctx = MiniRacer()
        ctx.eval(MOCKS + _load(PERSISTENCE) + """
;globalThis.__p = {
  WebStorageBackend: WebStorageBackend,
  IndexedDbBackend: IndexedDbBackend,
  MemoryBackend: MemoryBackend,
  DocumentStore: DocumentStore,
  migrateWebStorageDocuments: migrateWebStorageDocuments,
  createPersistentBackend: createPersistentBackend,
  WB_PREFIX: WB_PREFIX,
  ORIGIN_WARN_BYTES: ORIGIN_WARN_BYTES,
  STORAGE_WARN_BYTES: STORAGE_WARN_BYTES,
};
""")
        cls.ctx = ctx

    def test_webstorage_crud_and_index(self):
        js = self.ctx.eval(r"""
(async function(){
  var p = __p, ls = localStorage;
  ls._clear();
  var b = new p.WebStorageBackend();
  var doc = { document_id: 'd1', document_name: 'Les A', modified_at: '2026-01-01' };
  b.save(JSON.stringify(doc));
  b.save(JSON.stringify({ document_id: 'd2', document_name: 'Les B', modified_at: '2026-01-02' }));
  b.setCurrent('d1');
  var ok = b.load('d1').document_name === 'Les A'
      && b.list().length === 2
      && b.list()[0].document_id === 'd2'   // nieuwste eerst
      && b.currentId() === 'd1';
  b.rename('d1', 'Les A2');
  ok = ok && b.load('d1').document_name === 'Les A2';
  await b.remove('d2');
  ok = ok && b.list().length === 1 && b.load('d2') === null;
  var usage = b.usageBytes();
  ok = ok && typeof usage === 'number' && usage > 0;
  return ok;
})()
""")
        self.assertTrue(js)

    def test_indexeddb_backend_crud_sync_list(self):
        js = self.ctx.eval(r"""
(async function(){
  var p = __p;
  var b = await new p.IndexedDbBackend().ready();
  await b.save(JSON.stringify({ document_id: 'i1', document_name: 'IDB Les', modified_at: '2026-02-01' }));
  await b.save(JSON.stringify({ document_id: 'i2', document_name: 'IDB Les 2', modified_at: '2026-02-02' }));
  // list() is synchroon via in-memory index
  var idx = b.list();
  var ok = idx.length === 2 && idx[0].document_id === 'i2';
  var raw = await b.load('i1');
  ok = ok && raw && raw.document_name === 'IDB Les';
  await b.rename('i1', 'IDB Hernoemd');
  ok = ok && (await b.load('i1')).document_name === 'IDB Hernoemd';
  b.setCurrent('i2');
  ok = ok && b.currentId() === 'i2';
  await b.remove('i2');
  ok = ok && b.list().length === 1 && (await b.load('i2')) === null;
  return ok;
})()
""")
        self.assertTrue(js)

    def test_migration_copies_and_cleans_source(self):
        js = self.ctx.eval(r"""
(async function(){
  var p = __p, ls = localStorage;
  ls._clear();
  var src = new p.MemoryBackend();
  src.save(JSON.stringify({ document_id: 'm1', document_name: 'Mig 1', modified_at: '2026-03-01', pages: [] }));
  src.save(JSON.stringify({ document_id: 'm2', document_name: 'Mig 2', modified_at: '2026-03-02', pages: [] }));
  src.setCurrent('m1');
  var dst = new p.MemoryBackend();
  await p.migrateWebStorageDocuments(src, dst);
  var ok = src.list().length === 0
      && dst.list().length === 2
      && dst.currentId() === 'm1'
      && (await dst.load('m1')).document_name === 'Mig 1';
  return ok;
})()
""")
        self.assertTrue(js)

    def test_migration_failure_preserves_source(self):
        js = self.ctx.eval(r"""
(async function(){
  var p = __p;
  var src = new p.MemoryBackend();
  src.save(JSON.stringify({ document_id: 'x1', document_name: 'Blijf', modified_at: '2026-04-01', pages: [] }));
  var dst = new p.MemoryBackend();
  dst.save = async function(){ throw new Error('gesimuleerde IDB-fout'); };
  var threw = false;
  try { await p.migrateWebStorageDocuments(src, dst); } catch (e) { threw = /IDB-fout/.test(e.message); }
  var kept = src.load('x1') && src.load('x1').document_name === 'Blijf';
  return threw && kept;
})()
""")
        self.assertTrue(js)

    def test_create_persistent_backend_prefers_idb(self):
        js = self.ctx.eval(r"""
(async function(){
  var p = __p, ls = localStorage;
  ls._clear();
  var legacy = new p.WebStorageBackend();
  legacy.save(JSON.stringify({ document_id: 'c1', document_name: 'Overleef', modified_at: '2026-05-01' }));
  legacy.setCurrent('c1');
  var backend = await p.createPersistentBackend();
  var ok = backend instanceof p.IndexedDbBackend;
  var migrated = await backend.load('c1');
  ok = ok && migrated && migrated.document_name === 'Overleef'
      && backend.currentId() === 'c1';
  // bron is opgeruimd
  ok = ok && legacy.load('c1') === null;
  return ok;
})()
""")
        self.assertTrue(js)

    def test_document_store_open_flush_storageinfo(self):
        js = self.ctx.eval(r"""
(async function(){
  var p = __p;
  var backend = new p.MemoryBackend();
  var store = new p.DocumentStore(backend, { autosaveMs: 60000 });
  var doc = await store.open('Testdoc');
  var ok = !!doc && doc.document_name === 'Testdoc';
  doc.document_name = 'Testdoc hernoemd';
  var flushed = await store.flush();
  ok = ok && flushed === true;
  var info = store.storageInfo();
  ok = ok && typeof info.doc_bytes === 'number'
      && 'origin_bytes' in info
      && 'last_save_error' in info
      && typeof info.save_state === 'string';
  // async backend: open bestaand doc
  var backend2 = new p.MemoryBackend();
  backend2.save(JSON.stringify({ document_id: 'keep1', document_name: 'Bewaard', modified_at: '2026-06-01', pages: [] }));
  backend2.setCurrent('keep1');
  var store2 = new p.DocumentStore(backend2, { autosaveMs: 60000 });
  var opened = await store2.open();
  ok = ok && opened.document_id === 'keep1';
  return ok;
})()
""")
        self.assertTrue(js)


if __name__ == "__main__":
    unittest.main(verbosity=2)
