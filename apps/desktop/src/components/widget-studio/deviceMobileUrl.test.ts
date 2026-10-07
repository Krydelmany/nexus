import { describe, expect, it } from 'vitest'
import { isTailscaleUrl, resolveDeviceMobileUrls } from './deviceMobileUrl'

describe('resolveDeviceMobileUrls', () => {
  it('prefers the explicit VITE_DEVICE_URLS list', () => {
    expect(
      resolveDeviceMobileUrls('http://10.0.0.9:5173, http://192.168.0.10:5173', 'localhost'),
    ).toEqual(['http://10.0.0.9:5173', 'http://192.168.0.10:5173'])
  })

  it('accepts a single explicit VITE_DEVICE_URL', () => {
    expect(resolveDeviceMobileUrls('http://10.0.0.9:5173', 'localhost')).toEqual([
      'http://10.0.0.9:5173',
    ])
  })

  it('derives the device URL from the LAN host serving the desktop', () => {
    expect(resolveDeviceMobileUrls('', '192.168.0.10')).toEqual(['http://192.168.0.10:5173'])
    expect(resolveDeviceMobileUrls(undefined, 'pi.local')).toEqual(['http://pi.local:5173'])
  })

  it('returns no URLs on localhost so the panel can explain how to enable it', () => {
    expect(resolveDeviceMobileUrls('', 'localhost')).toEqual([])
    expect(resolveDeviceMobileUrls(undefined, '127.0.0.1')).toEqual([])
    expect(resolveDeviceMobileUrls('   ', '::1')).toEqual([])
    expect(resolveDeviceMobileUrls(undefined, '')).toEqual([])
  })
})

describe('isTailscaleUrl', () => {
  it('detects the Tailscale CGNAT range (100.64.0.0/10)', () => {
    expect(isTailscaleUrl('http://100.105.38.14:5173')).toBe(true)
    expect(isTailscaleUrl('http://100.64.0.1:5173')).toBe(true)
    expect(isTailscaleUrl('http://100.127.255.254:5173')).toBe(true)
  })

  it('rejects LAN, loopback and invalid URLs', () => {
    expect(isTailscaleUrl('http://10.20.24.134:5173')).toBe(false)
    expect(isTailscaleUrl('http://100.128.0.1:5173')).toBe(false)
    expect(isTailscaleUrl('http://localhost:5173')).toBe(false)
    expect(isTailscaleUrl('')).toBe(false)
    expect(isTailscaleUrl('nao é url')).toBe(false)
  })
})
