// Must be first — patch gRPC SSL before any other imports
// Norton antivirus intercepts TLS; this adds its CA to gRPC's trust store
import * as fs from 'fs';
import * as os from 'os';
import * as path from 'path';
import * as grpcLib from '@grpc/grpc-js';

const nortonCaPath = path.join(os.tmpdir(), 'norton-ca.pem');
if (fs.existsSync(nortonCaPath)) {
  const nortonCa = fs.readFileSync(nortonCaPath);
  const origCreateSsl = (grpcLib.credentials.createSsl as Function).bind(grpcLib.credentials);
  (grpcLib.credentials as any).createSsl = (rootCerts?: Buffer | null, ...args: any[]) => {
    const combined = rootCerts ? Buffer.concat([rootCerts, nortonCa]) : nortonCa;
    return origCreateSsl(combined, ...args);
  };
  console.log('Norton CA injected into gRPC trust store');
}

import * as dotenv from 'dotenv';
import express from 'express';
import { Spectrum, text } from 'spectrum-ts';
import { imessage } from 'spectrum-ts/providers';

dotenv.config({ path: '../.env' });

const PHOTON_PROJECT_ID = process.env.PHOTON_PROJECT_ID ?? '';
const PHOTON_PROJECT_SECRET = process.env.PHOTON_PROJECT_SECRET ?? '';
const SPECTRUM_PORT = parseInt(process.env.SPECTRUM_PORT ?? '3000', 10);

async function main() {
  // Inbound: handled by Photon webhook → FastAPI /photon-webhook
  // Spectrum here is used ONLY for outbound (sending replies + escalation alerts)
  const spectrum = await Spectrum({
    projectId: PHOTON_PROJECT_ID,
    projectSecret: PHOTON_PROJECT_SECRET,
    providers: [imessage.config()],
  });

  const iMsg = imessage(spectrum);
  console.log('Spectrum ready for outbound messages');

  // --- Outbound endpoint: FastAPI POSTs here to send replies + escalation alerts ---
  const app = express();
  app.use(express.json());

  app.post('/send', async (req, res) => {
    // to: phone number for logging
    // photon_user_id: Photon UUID — required for routing (phone alone not accepted by Photon)
    const { to, body, photon_user_id } = req.body as { to: string; body: string; photon_user_id?: string };
    if (!to || !body) {
      res.status(400).json({ error: 'to and body are required' });
      return;
    }
    try {
      const userId = photon_user_id ?? to;
      const recipient = await iMsg.user(userId);
      const space = await iMsg.space(recipient);
      await spectrum.send(space, text(body));
      console.log(`[outbound] -> ${to}: ${body.slice(0, 80)}`);
      res.json({ ok: true });
    } catch (err) {
      console.error('Outbound failed:', err);
      res.status(500).json({ error: String(err) });
    }
  });

  app.listen(SPECTRUM_PORT, () => {
    console.log(`Spectrum outbound endpoint on port ${SPECTRUM_PORT}`);
  });
}

main().catch(console.error);
