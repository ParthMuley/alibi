// Preloaded via: tsx --require ./grpc-patch.cjs index.ts
// Adds Norton antivirus CA to ALL gRPC SSL credential creation paths
const fs = require('fs');
const os = require('os');
const path = require('path');

const nortonCaPath = path.join(os.tmpdir(), 'norton-ca.pem');
if (!fs.existsSync(nortonCaPath)) {
  console.log('[grpc-patch] Norton CA not found, skipping');
  return;
}

const nortonCa = fs.readFileSync(nortonCaPath);

function patchCreateSsl(obj, label) {
  if (!obj || typeof obj.createSsl !== 'function') return;
  const orig = obj.createSsl.bind(obj);
  obj.createSsl = (rootCerts, ...args) => {
    const combined = rootCerts ? Buffer.concat([rootCerts, nortonCa]) : nortonCa;
    return orig(combined, ...args);
  };
  console.log(`[grpc-patch] Patched ${label}.createSsl`);
}

// Patch @grpc/grpc-js directly
try {
  const grpc = require('@grpc/grpc-js');
  patchCreateSsl(grpc.credentials, '@grpc/grpc-js credentials');
  // Also patch the ChannelCredentials class directly
  patchCreateSsl(grpc.ChannelCredentials, '@grpc/grpc-js ChannelCredentials');
} catch (e) {
  console.warn('[grpc-patch] Could not patch @grpc/grpc-js:', e.message);
}

// Patch nice-grpc (what @photon-ai/advanced-imessage actually imports)
try {
  const niceGrpc = require('nice-grpc');
  patchCreateSsl(niceGrpc.ChannelCredentials, 'nice-grpc ChannelCredentials');
} catch (e) {
  console.warn('[grpc-patch] Could not patch nice-grpc:', e.message);
}
