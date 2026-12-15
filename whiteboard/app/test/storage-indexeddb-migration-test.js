import assert from 'node:assert/strict'
import {
  DocumentStore, MemoryBackend, migrateWebStorageDocuments,
} from '../src/persistence.js'
import { WhiteboardDocument } from '../src/document.js'

class AsyncMemoryBackend extends MemoryBackend {
  async load(id) { return super.load(id) }
  async save(json) { return super.save(json) }
  async remove(id) { return super.remove(id) }
  async rename(id, name) { return super.rename(id, name) }
}

const source = new MemoryBackend()
const first = WhiteboardDocument.create('Eerste les')
const second = WhiteboardDocument.create('Tweede les')
source.save(JSON.stringify(first.toJSON()))
source.save(JSON.stringify(second.toJSON()))
source.setCurrent(first.document_id)

const target = new AsyncMemoryBackend()
await migrateWebStorageDocuments(source, target)

assert.equal(source.list().length, 0, 'oude records verdwijnen na succesvolle kopie')
assert.equal(target.list().length, 2, 'alle documenten worden gemigreerd')
assert.equal(target.currentId(), first.document_id, 'huidig document blijft behouden')
assert.equal((await target.load(first.document_id)).document_name, 'Eerste les')
assert.equal((await target.load(second.document_id)).document_name, 'Tweede les')

const protectedSource = new MemoryBackend()
const protectedDoc = WhiteboardDocument.create('Niet verliezen')
protectedSource.save(JSON.stringify(protectedDoc.toJSON()))
const failingTarget = new AsyncMemoryBackend()
failingTarget.save = async () => { throw new Error('gesimuleerde IndexedDB-fout') }
await assert.rejects(
  migrateWebStorageDocuments(protectedSource, failingTarget),
  /gesimuleerde IndexedDB-fout/,
)
assert.ok(protectedSource.load(protectedDoc.document_id),
  'mislukte kopie laat het brondocument intact')

const store = new DocumentStore(target, { autosaveMs: 1 })
const opened = await store.open()
assert.equal(opened.document_id, first.document_id, 'DocumentStore opent async backend')
opened.document_name = 'Eerste les hernoemd'
assert.equal(await store.flush(), true, 'async backend slaat op')
assert.equal((await target.load(first.document_id)).document_name, 'Eerste les hernoemd')

console.log('storage-indexeddb-migration: passed')
