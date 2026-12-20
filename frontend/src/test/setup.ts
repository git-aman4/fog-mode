import '@testing-library/jest-dom';

// jsdom does not implement canvas 2D; return null so SnowHeadline keeps its default cap height cleanly.
Object.defineProperty(HTMLCanvasElement.prototype, 'getContext', {
  value: () => null,
});
