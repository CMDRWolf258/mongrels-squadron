import { serveSnapshot, publishSnapshot } from '../../../lib/bgs-snapshot-store.js';
export const onRequestGet=context=>serveSnapshot(context);
export const onRequestPost=publishSnapshot;
