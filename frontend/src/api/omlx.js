import api from './request'

export const generateDialoguePodcast = (payload) =>
  api.post('/api/v1/omlx/dialogue-podcast', payload, { timeout: 120000 })

export const askDialogueHost = (payload) =>
  api.post('/api/v1/omlx/dialogue-ask', payload, { timeout: 35000 })

export const speakSentenceAudio = (text, voice_id = 'rose', lang = 'en') =>
  api.post('/api/v1/tts/speak', { text, voice_id, lang }, { responseType: 'blob', timeout: 30000 })

export const scoreShadowing = (audioBlob, referenceText) => {
  const form = new FormData()
  form.append('reference_text', referenceText)
  form.append('file', audioBlob, 'shadowing.webm')
  return api.post('/api/v1/omlx/shadowing-score', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 45000
  })
}

export const fetchBilingualLessonAudio = async (payload) => {
  const resp = await api.post('/api/v1/omlx/bilingual-lesson', payload, {
    responseType: 'blob',
    timeout: 60000
  })
  return resp
}

export const semanticSearch = (query, top_k = 10) =>
  api.post('/api/v1/omlx/semantic-search', { query, top_k }, { timeout: 30000 })

export const visionImportImage = (file) => {
  const form = new FormData()
  form.append('file', file, file.name || 'photo.jpg')
  return api.post('/api/v1/omlx/vision-import', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 60000
  })
}
