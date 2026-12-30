import test from 'node:test';
import assert from 'node:assert/strict';
import { INITIAL_CHART_ZOOM, MAX_CHART_ZOOM, wheelMultiplier, zoomAt } from '../src/chartZoom.ts';

const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-10, `${actual} != ${expected}`);

test('a noncentral pointer remains over the same original chart coordinate', () => {
  const z = zoomAt(INITIAL_CHART_ZOOM, .79, .23, 2);
  near(z.x + .79 * z.scale, .79);
  near(z.y + .23 * z.scale, .23);
});

test('successive zooms and zoom out keep the pointer fixed on both axes', () => {
  const a = zoomAt(INITIAL_CHART_ZOOM, .2, .8, 2);
  const x = .71, y = .42;
  const ox = (x - a.x) / a.scale, oy = (y - a.y) / a.scale;
  const b = zoomAt(a, x, y, 1.5);
  near(b.x + ox * b.scale, x);
  near(b.y + oy * b.scale, y);
  const c = zoomAt(b, x, y, 1 / 1.5);
  near(c.x, a.x); near(c.y, a.y);
});

test('zoom is bounded and returns to identity with no offset', () => {
  const a = zoomAt(INITIAL_CHART_ZOOM, .99, .01, 100);
  assert.equal(a.scale, MAX_CHART_ZOOM);
  assert.equal(zoomAt(a, .5, .5, 2), a);
  assert.deepEqual(zoomAt(a, .99, .01, .001), INITIAL_CHART_ZOOM);
});

test('zoom at chart edges and zoom out cannot expose empty viewport', () => {
  const a = zoomAt(INITIAL_CHART_ZOOM, 1, 0, 4);
  assert.deepEqual(a, {scale: 4, x: -3, y: 0});
  const b = zoomAt(a, 0, 1, .5);
  for (const v of [b.x, b.y]) assert.ok(v >= 1 - b.scale && v <= 0);
});

test('wheel direction, line units and page units', () => {
  assert.ok(wheelMultiplier(-100, 0, 404) > 1);
  assert.ok(wheelMultiplier(100, 0, 404) < 1);
  near(wheelMultiplier(-3, 1, 404), wheelMultiplier(-48, 0, 404));
  near(wheelMultiplier(1, 2, 150), wheelMultiplier(150, 0, 150));
  assert.equal(wheelMultiplier(0, 0, 404), 1);
});
