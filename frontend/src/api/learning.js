/**
 * Curated daily topics, multi-voice sentence TTS, English level test,
 * vocabulary notebook (SRS), and grammar analysis API wrappers.
 */
import request from './request'

export const getCuratedTopics = () => request.get('/api/v1/curated/topics')

export const getDailyCuratedArticles = ({ date = null, topic = null } = {}) =>
  request.get('/api/v1/curated/daily', {
    params: {
      ...(date ? { date } : {}),
      ...(topic ? { topic } : {})
    }
  })

export const refreshDailyCurated = ({ date = null, topic = null } = {}) =>
  request.post('/api/v1/curated/refresh', null, {
    params: {
      ...(date ? { date } : {}),
      ...(topic ? { topic } : {})
    }
  })

export const getAvailableVoices = () => request.get('/api/v1/tts/voices')

export const prepareArticleTTS = (articleId, voiceId = 'jack') =>
  request.post(`/api/v1/tts/articles/${articleId}/prepare`, { voice_id: voiceId })

export const getPlaybackMode = () => request.get('/api/v1/tts/playback-mode')

export const setServerPlaybackMode = (playMode) =>
  request.put('/api/v1/tts/playback-mode', { play_mode: playMode })

export const getLevelTest = () => request.get('/api/v1/learning/level-test')

export const submitLevelTest = (answers) =>
  request.post('/api/v1/learning/level-test/submit', { answers })

export const getLearningProfile = () => request.get('/api/v1/learning/profile')

export const getArticleHighlights = (articleId) =>
  request.get(`/api/v1/learning/articles/${articleId}/highlights`)

export const analyzeSentence = (articleId, { sentenceIndex, sentenceText = null, readingLevel = null }) =>
  request.post(`/api/v1/learning/articles/${articleId}/analyze-sentence`, {
    sentence_index: sentenceIndex,
    ...(sentenceText ? { sentence_text: sentenceText } : {}),
    ...(readingLevel ? { reading_level: readingLevel } : {})
  })

export const listVocab = (dueOnly = false) =>
  request.get('/api/v1/learning/vocab', { params: { due_only: dueOnly } })

export const addVocab = (payload) =>
  request.post('/api/v1/learning/vocab', payload)

export const reviewVocab = (vocabId, quality) =>
  request.post(`/api/v1/learning/vocab/${vocabId}/review`, { quality })
