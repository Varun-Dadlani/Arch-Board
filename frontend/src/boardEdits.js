const collections = ['nodes', 'edges', 'entities']
const nodeUiFields = new Set(['selected', 'dragging', 'resizing', 'measured', 'positionAbsolute'])

const keyFor = (collection, item) => collection === 'entities' ? item.name?.toLowerCase() : item.id

function comparable(collection, item) {
  if (!item || collection === 'entities') return item
  return Object.fromEntries(Object.entries(item).filter(([key]) =>
    collection === 'nodes' ? !nodeUiFields.has(key) : key !== 'selected'
  ))
}

function equal(first, second) {
  if (first === second) return true
  if (!first || !second || typeof first !== 'object' || typeof second !== 'object') return false
  if (Array.isArray(first) !== Array.isArray(second)) return false
  const keys = Object.keys(first)
  return keys.length === Object.keys(second).length &&
    keys.every(key => Object.hasOwn(second, key) && equal(first[key], second[key]))
}

export function boardEdits(base, target) {
  const edits = []
  for (const collection of collections) {
    if (base[collection] === target[collection]) continue
    const before = new Map(base[collection].map(item => [keyFor(collection, item), item]))
    const after = new Map(target[collection].map(item => [keyFor(collection, item), item]))
    for (const key of new Set([...before.keys(), ...after.keys()])) {
      if (before.get(key) === after.get(key)) continue
      const oldItem = comparable(collection, before.get(key) ?? null)
      const newItem = comparable(collection, after.get(key) ?? null)
      if (!equal(oldItem, newItem)) edits.push({ collection, key, before: oldItem, after: newItem })
    }
  }
  return edits
}

export function rebaseBoardEdits(edits, document) {
  const result = { ...document }
  for (const { collection, key, before, after } of edits) {
    const items = result[collection]
    const index = items.findIndex(item => keyFor(collection, item) === key)
    const current = comparable(collection, items[index] ?? null)
    if (equal(current, after)) continue
    if (!equal(current, before)) return null
    if (after === null) result[collection] = items.filter((_, i) => i !== index)
    else if (index === -1) result[collection] = [...items, after]
    else result[collection] = items.map((item, i) => i === index ? after : item)
  }
  return result
}

export function reconcileCanvasNodes(currentNodes, incomingNodes) {
  const currentById = new Map(currentNodes.map(node => [node.id, node]))
  return incomingNodes.map(incoming => {
    const current = currentById.get(incoming.id)
    if (!current) return incoming

    const node = comparable('nodes', incoming)
    if (equal(comparable('nodes', current), node)) return current

    // Measurements belong to this browser. Losing them on every remote move
    // makes React Flow treat an already-rendered node as unmeasured again.
    for (const field of nodeUiFields) {
      if (field !== 'positionAbsolute' && Object.hasOwn(current, field)) {
        node[field] = current[field]
      }
    }
    return node
  })
}
