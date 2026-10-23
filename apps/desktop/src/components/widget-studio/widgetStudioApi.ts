import { WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import type { DeviceLayout, Widget, WidgetSize } from 'shared-types'
import { SERVER_URL } from '../../config'
import type { SkinMeta, StoredSkinMeta } from './widgetStudioState'

export interface StudioLayoutResponse {
  status: 'ok'
  layout: DeviceLayout
}

export interface SkinLibraryResponse {
  skins: SkinMeta[]
}

export interface SkinDetailResponse {
  status: 'ok'
  skin: StoredSkinMeta & { html: string }
}

export interface SkinStatusResponse {
  status: 'ok'
  saved: boolean
  skin: StoredSkinMeta | null
}

export interface SkinSaveResponse {
  status: 'ok' | 'duplicate'
  skin: StoredSkinMeta
  message: string
}

export interface StudioOkResponse {
  status: 'ok'
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isWidgetSize(value: unknown): value is WidgetSize {
  // Fonte única: a lista de tamanhos vem de shared-types (12 presets).
  return typeof value === 'string' && Object.prototype.hasOwnProperty.call(WIDGET_SIZE_DIMENSIONS, value)
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

function isStringRecord(value: unknown): boolean {
  return isRecord(value) && Object.values(value).every(entry => typeof entry === 'string')
}

function isActionPayload(value: unknown): boolean {
  return isRecord(value)
    && typeof value.command === 'string'
    && (value.args === undefined || isRecord(value.args))
}

function isButtonItem(value: unknown): boolean {
  return isRecord(value)
    && typeof value.label === 'string'
    && isActionPayload(value.action)
    && (value.icon === undefined || typeof value.icon === 'string')
    && (value.sublabel === undefined || typeof value.sublabel === 'string')
    && (value.accent === undefined || typeof value.accent === 'string')
}

function isWidgetBase(value: unknown): value is Record<string, unknown> {
  return isRecord(value)
    && typeof value.id === 'string'
    && (value.type === 'button' || value.type === 'button_grid' || value.type === 'slider' || value.type === 'text'
      || value.type === 'timer' || value.type === 'stat' || value.type === 'media_player' || value.type === 'html'
      || value.type === 'system_monitor' || value.type === 'pomodoro' || value.type === 'reminder' || value.type === 'weather'
      || value.type === 'clock' || value.type === 'stopwatch' || value.type === 'battery' || value.type === 'action_panel')
    && (value.label === undefined || typeof value.label === 'string')
    && (value.gridColumn === undefined || isFiniteNumber(value.gridColumn))
    && (value.gridRow === undefined || isFiniteNumber(value.gridRow))
    && (value.size === undefined || isWidgetSize(value.size))
    && (value._source_plugin === undefined || typeof value._source_plugin === 'string')
    && (value._style === undefined || isStringRecord(value._style))
}

function isLayoutWidget(value: unknown): value is Widget {
  if (!isWidgetBase(value)) return false

  switch (value.type) {
    case 'button':
      return isActionPayload(value.action) && (value.icon === undefined || typeof value.icon === 'string')
    case 'button_grid':
      return Array.isArray(value.buttons)
        && value.buttons.every(isButtonItem)
        && (value.columns === undefined || value.columns === 2 || value.columns === 3 || value.columns === 4)
    case 'slider':
      return isFiniteNumber(value.min) && isFiniteNumber(value.max) && isFiniteNumber(value.value) && isActionPayload(value.action)
    case 'text':
      return typeof value.content === 'string'
    case 'timer':
      return (value.mode === 'countdown' || value.mode === 'alarm')
        && isFiniteNumber(value.duration)
        && isFiniteNumber(value.remaining)
        && typeof value.running === 'boolean'
    case 'stat':
      return typeof value.value === 'string'
        && (value.unit === undefined || typeof value.unit === 'string')
        && (value.last_updated === undefined || value.last_updated === null || typeof value.last_updated === 'string')
        && isFiniteNumber(value.interval)
    case 'media_player':
      return typeof value.title === 'string'
        && typeof value.artist === 'string'
        && typeof value.album === 'string'
        && typeof value.playing === 'boolean'
        && isFiniteNumber(value.position_s)
        && isFiniteNumber(value.duration_s)
        && isFiniteNumber(value.volume)
        && isRecord(value.actions)
        && isActionPayload(value.actions.play_pause)
        && isActionPayload(value.actions.next)
        && isActionPayload(value.actions.previous)
        && isActionPayload(value.actions.set_volume)
        && isActionPayload(value.actions.seek)
    case 'html':
      return typeof value.html === 'string'
    case 'system_monitor':
      return isFiniteNumber(value.cpu_percent)
        && isFiniteNumber(value.ram_used_mb)
        && isFiniteNumber(value.ram_total_mb)
    case 'pomodoro':
      return (value.phase === 'focus' || value.phase === 'short_break' || value.phase === 'long_break')
        && isFiniteNumber(value.remaining)
        && typeof value.running === 'boolean'
        && isFiniteNumber(value.sessions_completed)
        && isFiniteNumber(value.total_sessions)
        && isFiniteNumber(value.work_duration)
        && isFiniteNumber(value.short_break_duration)
        && isFiniteNumber(value.long_break_duration)
        && typeof value.auto_advance === 'boolean'
    case 'reminder':
      return typeof value.title === 'string'
        && typeof value.time === 'string'
        && typeof value.done === 'boolean'
        && typeof value.due === 'boolean'
    case 'weather':
      return typeof value.city === 'string'
        && typeof value.value === 'string'
        && typeof value.unit === 'string'
        && (value.condition === 'clear' || value.condition === 'clouds' || value.condition === 'fog' || value.condition === 'rain' || value.condition === 'snow' || value.condition === 'storm')
        && typeof value.is_day === 'boolean'
        && (value.temp_trend === 'up' || value.temp_trend === 'down' || value.temp_trend === 'same')
        && isFiniteNumber(value.interval)
    case 'clock':
      return typeof value.use_24h === 'boolean'
        && typeof value.show_seconds === 'boolean'
        && typeof value.show_date === 'boolean'
        && (value.timezone === undefined || value.timezone === null || typeof value.timezone === 'string')
    case 'stopwatch':
      return typeof value.running === 'boolean'
        && isFiniteNumber(value.elapsed_cs)
        && (value.laps === undefined || (Array.isArray(value.laps)
          && value.laps.every(lap => isRecord(lap) && isFiniteNumber(lap.index) && isFiniteNumber(lap.total_cs))))
    case 'battery':
      return typeof value.present === 'boolean'
        && isFiniteNumber(value.percent)
        && typeof value.plugged === 'boolean'
        && (value.time_left_min === undefined || value.time_left_min === null || isFiniteNumber(value.time_left_min))
    case 'action_panel':
      return typeof value.plugin_id === 'string'
  }

  return false
}

function isDeviceLayout(value: unknown): value is DeviceLayout {
  return isRecord(value)
    && (value.columns === 2 || value.columns === 3 || value.columns === 4)
    && Array.isArray(value.widgets)
    && value.widgets.every(isLayoutWidget)
    && (value.rows === undefined || typeof value.rows === 'number')
    && (value.theme === undefined || isStringRecord(value.theme))
}

function isStoredSkinMeta(value: unknown): value is StoredSkinMeta & Record<string, unknown> {
  return isRecord(value)
    && typeof value.id === 'string'
    && typeof value.name === 'string'
    && (value.widget_type === 'media_player' || value.widget_type === 'system_monitor' || value.widget_type === 'button_grid')
    && typeof value.created_at === 'string'
    && (value.description === undefined || typeof value.description === 'string')
}

function isSkinMeta(value: unknown): value is SkinMeta {
  return isStoredSkinMeta(value) && typeof value.html_length === 'number'
}

function isStudioLayoutResponse(data: unknown): data is StudioLayoutResponse {
  return isRecord(data) && data.status === 'ok' && isDeviceLayout(data.layout)
}

function isSkinLibraryResponse(data: unknown): data is SkinLibraryResponse {
  return isRecord(data) && Array.isArray(data.skins) && data.skins.every(isSkinMeta)
}

function isSkinDetailResponse(data: unknown): data is SkinDetailResponse {
  return isRecord(data)
    && data.status === 'ok'
    && isStoredSkinMeta(data.skin)
    && typeof data.skin.html === 'string'
}

function isSkinStatusResponse(data: unknown): data is SkinStatusResponse {
  return isRecord(data)
    && data.status === 'ok'
    && typeof data.saved === 'boolean'
    && (data.skin === null || isStoredSkinMeta(data.skin))
}

function isSkinSaveResponse(data: unknown): data is SkinSaveResponse {
  return isRecord(data)
    && (data.status === 'ok' || data.status === 'duplicate')
    && isStoredSkinMeta(data.skin)
    && typeof data.message === 'string'
}

function isStudioOkResponse(data: unknown): data is StudioOkResponse {
  return isRecord(data) && data.status === 'ok'
}

async function requestJson<T>(
  path: string,
  init: RequestInit,
  fallbackMessage: string,
  isExpectedResponse: (data: unknown) => data is T,
): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${SERVER_URL}${path}`, init)
  } catch {
    throw new Error(fallbackMessage)
  }

  if (!response.ok) throw new Error(fallbackMessage)

  let data: unknown
  try {
    data = await response.json()
  } catch {
    throw new Error(fallbackMessage)
  }

  if (isRecord(data) && data.status === 'error') {
    throw new Error(typeof data.message === 'string' ? data.message : fallbackMessage)
  }

  if (!isExpectedResponse(data)) throw new Error(fallbackMessage)
  return data
}

const jsonPost = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export function requestWidgetResize(widgetId: string, size: WidgetSize) {
  return requestJson(
    '/api/widget/resize',
    jsonPost({ widget_id: widgetId, size }),
    'Não foi possível redimensionar o widget.',
    isStudioLayoutResponse,
  )
}

export type ResizePreview =
  | { status: 'ok'; widgets: Widget[] }
  | { status: 'blocked'; message: string }

/**
 * Pergunta ao Core como o painel ficaria com aquele tamanho (compactação e limites da
 * grade incluídos), sem aplicar nada. "Não cabe" é um resultado esperado e volta como
 * `blocked`; só falha de transporte ou resposta inválida lança.
 */
export async function requestWidgetResizePreview(widgetId: string, size: WidgetSize): Promise<ResizePreview> {
  const fallbackMessage = 'Não foi possível simular o tamanho.'
  let response: Response
  try {
    response = await fetch(`${SERVER_URL}/api/widget/resize/preview`, jsonPost({ widget_id: widgetId, size }))
  } catch {
    throw new Error(fallbackMessage)
  }
  if (!response.ok) throw new Error(fallbackMessage)

  let data: unknown
  try {
    data = await response.json()
  } catch {
    throw new Error(fallbackMessage)
  }

  if (isRecord(data) && data.status === 'error' && typeof data.message === 'string') {
    return { status: 'blocked', message: data.message }
  }
  if (!isStudioLayoutResponse(data)) throw new Error(fallbackMessage)
  return { status: 'ok', widgets: data.layout.widgets }
}

export function requestWidgetMove(widgetId: string, gridColumn: number, gridRow: number) {
  return requestJson(
    '/api/widget/move',
    jsonPost({ widget_id: widgetId, grid_column: gridColumn, grid_row: gridRow }),
    'Não foi possível mover o widget.',
    isStudioLayoutResponse,
  )
}

export function requestWidgetConfig(
  widgetId: string,
  config: Record<string, string | number | boolean>,
) {
  return requestJson(
    '/api/widget/config',
    jsonPost({ widget_id: widgetId, config }),
    'Não foi possível atualizar o conteúdo do widget.',
    isStudioLayoutResponse,
  )
}

export function requestSkinLibrary() {
  return requestJson('/api/skins', {}, 'Não foi possível carregar as skins.', isSkinLibraryResponse)
}

export function requestSkinDetail(skinId: string) {
  return requestJson(
    `/api/skins/${encodeURIComponent(skinId)}`,
    {},
    'Não foi possível carregar o preview.',
    isSkinDetailResponse,
  )
}

export function requestSkinStatus(widgetId: string) {
  return requestJson(
    `/api/skins/status/${encodeURIComponent(widgetId)}`,
    {},
    'Não foi possível consultar a skin ativa.',
    isSkinStatusResponse,
  )
}

export function requestApplySkin(skinId: string, widgetId: string) {
  return requestJson(
    `/api/skins/${encodeURIComponent(skinId)}/apply`,
    jsonPost({ widget_id: widgetId }),
    'Não foi possível aplicar a skin.',
    isStudioLayoutResponse,
  )
}

export function requestClearSkin(widgetId: string) {
  return requestJson(
    '/api/skins/clear',
    jsonPost({ widget_id: widgetId }),
    'Não foi possível restaurar a aparência nativa.',
    isStudioLayoutResponse,
  )
}

export function requestSaveSkin(widgetId: string, name: string) {
  return requestJson(
    '/api/skins',
    jsonPost({ widget_id: widgetId, name }),
    'Não foi possível salvar a skin.',
    isSkinSaveResponse,
  )
}

export function requestDeleteSkin(skinId: string) {
  return requestJson(
    `/api/skins/${encodeURIComponent(skinId)}`,
    { method: 'DELETE' },
    'Não foi possível excluir a skin.',
    isStudioOkResponse,
  )
}
