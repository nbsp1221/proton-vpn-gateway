import { describe, expect, it } from 'vitest';
import { getLoadTier } from '@/components/server-load';

describe('getLoadTier', () => {
  it('maps Proton VPN official load thresholds accurately', () => {
    expect(getLoadTier(null)).toBe('unknown');
    expect(getLoadTier(0)).toBe('low');
    expect(getLoadTier(75)).toBe('low');
    expect(getLoadTier(76)).toBe('mid');
    expect(getLoadTier(90)).toBe('mid');
    expect(getLoadTier(91)).toBe('high');
    expect(getLoadTier(100)).toBe('high');
  });
});
