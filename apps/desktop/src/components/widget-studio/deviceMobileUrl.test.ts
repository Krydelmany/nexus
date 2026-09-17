import { describe, expect, it } from 'vitest'
import { resolveDeviceMobileUrl } from './deviceMobileUrl'

describe('resolveDeviceMobileUrl', () => {
  it('prefers an explicit VITE_DEVICE_URL', () => {
    expect(resolveDeviceMobileUrl('http://10.0.0.9:5173', 'localhost')).toBe('http://10.0.0.9:5173')
  })

  it('derives the device URL from the LAN host serving the desktop', () => {
    expect(resolveDeviceMobileUrl('', '192.168.0.10')).toBe('http://192.168.0.10:5173')
    expect(resolveDeviceMobileUrl(undefined, 'pi.local')).toBe('http://pi.local:5173')
  })

  it('returns null on localhost so the panel can explain how to enable it', () => {
    expect(resolveDeviceMobileUrl('', 'localhost')).toBeNull()
    expect(resolveDeviceMobileUrl(undefined, '127.0.0.1')).toBeNull()
    expect(resolveDeviceMobileUrl('   ', '::1')).toBeNull()
    expect(resolveDeviceMobileUrl(undefined, '')).toBeNull()
  })
})
