import { useMemo, useState } from 'react'
import { FiPlus, FiTrash2, FiX } from 'react-icons/fi'

const fieldTypes = ['string', 'text', 'integer', 'number', 'boolean', 'date', 'datetime']
const operationLabels = [
  ['create', 'Create'],
  ['read', 'Read'],
  ['update', 'Update'],
  ['delete', 'Delete'],
]

function createEntity() {
  return {
    id: crypto.randomUUID(),
    name: '',
    fields: [{ id: crypto.randomUUID(), name: '', type: 'string', required: true, unique: false }],
    operations: { create: true, read: true, update: true, delete: true },
  }
}

function normalizeEntity(entity) {
  return {
    name: entity.name.trim(),
    fields: entity.fields.map(({ name, type, required, unique }) => ({
      name: name.trim(), type, required: Boolean(required), unique: Boolean(unique),
    })),
    operations: Object.fromEntries(operationLabels.map(([key]) => [key, entity.operations?.[key] !== false])),
  }
}

export default function DataModelDialog({ entities, onClose, onSave }) {
  const [draft, setDraft] = useState(() => entities.map(entity => ({
    ...entity,
    id: crypto.randomUUID(),
    fields: (entity.fields || []).map(field => ({ ...field, id: crypto.randomUUID() })),
    operations: { create: true, read: true, update: true, delete: true, ...entity.operations },
  })))
  const [error, setError] = useState('')
  const normalized = useMemo(() => draft.map(normalizeEntity), [draft])

  const updateEntity = (entityId, update) => {
    setDraft(current => current.map(entity => entity.id === entityId ? update(entity) : entity))
    setError('')
  }

  const save = event => {
    event.preventDefault()
    const identifier = /^[A-Za-z][A-Za-z0-9_]*$/
    const entityNames = new Set()
    for (const entity of normalized) {
      if (!identifier.test(entity.name)) return setError('Entity names must start with a letter and contain only letters, numbers, or underscores.')
      const entityKey = entity.name.toLowerCase()
      if (entityNames.has(entityKey)) return setError(`Entity “${entity.name}” is listed more than once.`)
      entityNames.add(entityKey)
      const fieldNames = new Set()
      for (const field of entity.fields) {
        if (!identifier.test(field.name) || ['id', 'metadata', 'registry'].includes(field.name.toLowerCase())) {
          return setError(`“${field.name || '(blank)'}” is not a valid field name for ${entity.name}.`)
        }
        const fieldKey = field.name.toLowerCase()
        if (fieldNames.has(fieldKey)) return setError(`Field “${field.name}” appears more than once in ${entity.name}.`)
        fieldNames.add(fieldKey)
      }
    }
    onSave(normalized)
  }

  return (
    <div className="create-board-backdrop data-model-backdrop" onMouseDown={event => {
      if (event.target === event.currentTarget) onClose()
    }}>
      <section className="create-board-dialog data-model-dialog" role="dialog" aria-modal="true" aria-labelledby="data-model-title">
        <header className="data-model-heading">
          <div>
            <span className="eyebrow">APPLICATION DATA</span>
            <h2 id="data-model-title">Entities and operations</h2>
            <p>Describe the records in your app. ArchBoard will generate models and selected CRUD routes.</p>
          </div>
          <button className="modal-close" type="button" aria-label="Close data model" onClick={onClose}><FiX /></button>
        </header>

        <form onSubmit={save}>
          <div className="data-model-entities">
            {draft.map((entity, entityIndex) => (
              <article className="data-entity-card" key={entity.id}>
                <div className="data-entity-title">
                  <label>
                    <span>Entity name</span>
                    <input
                      value={entity.name}
                      onChange={event => updateEntity(entity.id, current => ({ ...current, name: event.target.value }))}
                      placeholder="e.g. Task"
                      maxLength={60}
                      required
                    />
                  </label>
                  <button className="data-icon-button" type="button" aria-label={`Remove entity ${entity.name || entityIndex + 1}`} onClick={() => setDraft(current => current.filter(item => item.id !== entity.id))}>
                    <FiTrash2 />
                  </button>
                </div>

                <div className="data-fields-heading"><strong>Fields</strong><span>Every record gets an automatic integer ID.</span></div>
                <div className="data-field-list">
                  {entity.fields.map((field, fieldIndex) => (
                    <div className="data-field-row" key={field.id}>
                      <label className="data-field-name">
                        {fieldIndex === 0 && <span>Field name</span>}
                        <input
                          value={field.name}
                          onChange={event => updateEntity(entity.id, current => ({ ...current, fields: current.fields.map(item => item.id === field.id ? { ...item, name: event.target.value } : item) }))}
                          placeholder="e.g. title"
                          maxLength={60}
                          required
                        />
                      </label>
                      <label className="data-field-type">
                        {fieldIndex === 0 && <span>Type</span>}
                        <select value={field.type} onChange={event => updateEntity(entity.id, current => ({ ...current, fields: current.fields.map(item => item.id === field.id ? { ...item, type: event.target.value } : item) }))}>
                          {fieldTypes.map(type => <option key={type} value={type}>{type}</option>)}
                        </select>
                      </label>
                      <label className="data-field-check"><input type="checkbox" checked={field.required} onChange={event => updateEntity(entity.id, current => ({ ...current, fields: current.fields.map(item => item.id === field.id ? { ...item, required: event.target.checked } : item) }))} /><span>Required</span></label>
                      <label className="data-field-check"><input type="checkbox" checked={field.unique} onChange={event => updateEntity(entity.id, current => ({ ...current, fields: current.fields.map(item => item.id === field.id ? { ...item, unique: event.target.checked } : item) }))} /><span>Unique</span></label>
                      <button className="data-icon-button" type="button" aria-label={`Remove field ${field.name || fieldIndex + 1}`} onClick={() => updateEntity(entity.id, current => ({ ...current, fields: current.fields.filter(item => item.id !== field.id) }))}><FiX /></button>
                    </div>
                  ))}
                </div>
                <button className="data-add-field" type="button" onClick={() => updateEntity(entity.id, current => ({ ...current, fields: [...current.fields, { id: crypto.randomUUID(), name: '', type: 'string', required: false, unique: false }] }))}>
                  <FiPlus aria-hidden="true" /> Add field
                </button>

                <fieldset className="data-operations">
                  <legend>Generate operations</legend>
                  {operationLabels.map(([key, label]) => (
                    <label key={key}><input type="checkbox" checked={entity.operations?.[key] !== false} onChange={event => updateEntity(entity.id, current => ({ ...current, operations: { ...current.operations, [key]: event.target.checked } }))} /><span>{label}</span></label>
                  ))}
                </fieldset>
              </article>
            ))}
            {draft.length === 0 && <p className="data-model-empty">No entities yet. Add one to start defining your application data.</p>}
          </div>

          <button className="data-add-entity" type="button" onClick={() => setDraft(current => [...current, createEntity()])}>
            <FiPlus aria-hidden="true" /> Add entity
          </button>
          {error && <p className="data-model-error" role="alert">{error}</p>}
          <div className="create-board-actions">
            <button className="secondary" type="button" onClick={onClose}>Cancel</button>
            <button className="primary" type="submit">Save data model</button>
          </div>
        </form>
      </section>
    </div>
  )
}
