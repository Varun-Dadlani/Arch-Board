import { useMemo, useState } from 'react'
import { FiDatabase, FiPlus, FiTrash2, FiX } from 'react-icons/fi'
import { createEntity, hasEntityChanges, normalizeEntity, operationLabels, validateEntityDraft } from './entityDraft.js'

const fieldTypes = {
  string: 'Short text', text: 'Long text', integer: 'Integer', number: 'Number',
  boolean: 'True / false', date: 'Date', datetime: 'Date and time',
}

export default function DataModelDialog({ entities, onClose, onSave, onError }) {
  const [draft, setDraft] = useState(() => entities.map(entity => ({
    ...entity,
    id: crypto.randomUUID(),
    fields: (entity.fields || []).map(field => ({ ...field, id: crypto.randomUUID() })),
    operations: { create: true, read: true, update: true, delete: true, ...entity.operations },
  })))
  const normalized = useMemo(() => draft.map(normalizeEntity), [draft])

  const hasChanges = hasEntityChanges(entities, normalized)

  const updateEntity = (entityId, update) => {
    setDraft(current => current.map(entity => entity.id === entityId ? update(entity) : entity))
  }

  const save = event => {
    event.preventDefault()
    if (!hasChanges) return onClose()
    const validationError = validateEntityDraft(normalized)
    if (validationError) return onError(validationError)
    const saveError = onSave(normalized)
    if (saveError) onError(saveError)
  }

  return (
    <div className="create-board-backdrop data-model-backdrop" onMouseDown={event => {
      if (event.target === event.currentTarget) onClose()
    }}>
      <section className="create-board-dialog data-model-dialog" role="dialog" aria-modal="true" aria-labelledby="data-model-title">
        <header className="data-model-heading">
          <FiDatabase className="data-model-icon" aria-hidden="true" />
          <div>
            <h2 id="data-model-title">Data model</h2>
            <p>Define the records your app stores and choose which API routes to generate.</p>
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

                <div className="data-fields-heading"><strong>Fields</strong><span>Each record gets an integer ID automatically.</span></div>
                <div className="data-field-list">
                  {entity.fields.map((field, fieldIndex) => (
                    <div className="data-field-row" key={field.id}>
                      <label className="data-field-name">
                        {fieldIndex === 0 && <span>Field name</span>}
                        <input
                          aria-label={`Field name ${fieldIndex + 1}`}
                          value={field.name}
                          onChange={event => updateEntity(entity.id, current => ({ ...current, fields: current.fields.map(item => item.id === field.id ? { ...item, name: event.target.value } : item) }))}
                          placeholder="e.g. title"
                          maxLength={60}
                          required
                        />
                      </label>
                      <label className="data-field-type">
                        {fieldIndex === 0 && <span>Data type</span>}
                        <select aria-label={`Data type for ${field.name || fieldIndex + 1}`} value={field.type} onChange={event => updateEntity(entity.id, current => ({ ...current, fields: current.fields.map(item => item.id === field.id ? { ...item, type: event.target.value } : item) }))}>
                          {Object.entries(fieldTypes).map(([type, label]) => <option key={type} value={type}>{label}</option>)}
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
                  <legend>API operations</legend>
                  {operationLabels.map(([key, label]) => (
                    <label key={key}><input type="checkbox" checked={entity.operations?.[key] !== false} onChange={event => updateEntity(entity.id, current => ({ ...current, operations: { ...current.operations, [key]: event.target.checked } }))} /><span>{label}</span></label>
                  ))}
                </fieldset>
              </article>
            ))}
            {draft.length === 0 && <p className="data-model-empty">Add your first entity, such as Task or Customer, then define its fields.</p>}
          </div>

          <button className="data-add-entity" type="button" onClick={() => setDraft(current => [...current, createEntity()])}>
            <FiPlus aria-hidden="true" /> Add entity
          </button>
          <div className="create-board-actions">
            <button className="secondary" type="button" onClick={onClose}>Cancel</button>
            <button className="primary" type="submit">Save data model</button>
          </div>
        </form>
      </section>
    </div>
  )
}
