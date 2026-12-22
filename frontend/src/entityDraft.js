export const operationLabels = [
  ['create', 'Create'],
  ['read', 'Read'],
  ['update', 'Update'],
  ['delete', 'Delete'],
]

export function createEntity() {
  return {
    id: crypto.randomUUID(),
    name: '',
    fields: [{ id: crypto.randomUUID(), name: '', type: 'string', required: true, unique: false }],
    operations: { create: true, read: true, update: true, delete: true },
  }
}

export function normalizeEntity(entity) {
  return {
    name: entity.name.trim(),
    fields: entity.fields.map(({ name, type, required, unique }) => ({
      name: name.trim(), type, required: Boolean(required), unique: Boolean(unique),
    })),
    operations: Object.fromEntries(operationLabels.map(([key]) => [key, entity.operations?.[key] !== false])),
  }
}

export function hasEntityChanges(original, normalized) {
  return JSON.stringify(original.map(normalizeEntity)) !== JSON.stringify(normalized)
}

export function validateEntityDraft(normalized) {
  const identifier = /^[A-Za-z][A-Za-z0-9_]*$/
  const entityNames = new Set()
  for (const entity of normalized) {
    if (!identifier.test(entity.name)) return 'Entity names must start with a letter and contain only letters, numbers, or underscores.'
    const entityKey = entity.name.toLowerCase()
    if (entityNames.has(entityKey)) return `Entity “${entity.name}” is listed more than once.`
    entityNames.add(entityKey)
    const fieldNames = new Set()
    for (const field of entity.fields) {
      if (!identifier.test(field.name) || ['id', 'metadata', 'registry'].includes(field.name.toLowerCase())) {
        return `“${field.name || '(blank)'}” is not a valid field name for ${entity.name}.`
      }
      const fieldKey = field.name.toLowerCase()
      if (fieldNames.has(fieldKey)) return `Field “${field.name}” appears more than once in ${entity.name}.`
      fieldNames.add(fieldKey)
    }
  }
  return null
}
