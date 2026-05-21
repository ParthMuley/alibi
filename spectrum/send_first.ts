/**
 * Sends a message FROM our Photon number TO a real phone number.
 * This establishes the conversation on Photon's side.
 * The recipient can then reply and our Spectrum listener will receive it.
 *
 * Usage: NODE_TLS_REJECT_UNAUTHORIZED=0 tsx send_first.ts +1XXXXXXXXXX
 */
import * as dotenv from 'dotenv';
import { Spectrum, text, cloud } from 'spectrum-ts';
import { imessage } from 'spectrum-ts/providers';

dotenv.config({ path: '../.env' });

const PROJECT_ID = process.env.PHOTON_PROJECT_ID ?? '';
const PROJECT_SECRET = process.env.PHOTON_PROJECT_SECRET ?? '';
const ASSIGNED_PHONE = process.env.PHOTON_IMESSAGE_PHONE ?? '';
const IMESSAGE_ADDRESS = process.env.SPECTRUM_IMESSAGE_ADDRESS ?? 'imessage.spectrum.photon.codes:443';

const recipientPhone = process.argv[2];
if (!recipientPhone) {
  console.error('Usage: tsx send_first.ts +1XXXXXXXXXX');
  process.exit(1);
}

async function sendFirst() {
  const { token } = await cloud.issueImessageTokens(PROJECT_ID, PROJECT_SECRET) as any;

  const spectrum = await Spectrum({
    projectId: PROJECT_ID,
    projectSecret: PROJECT_SECRET,
    providers: [imessage.config({
      clients: [{ address: IMESSAGE_ADDRESS, token, phone: ASSIGNED_PHONE }]
    })],
  });

  const iMsg = imessage(spectrum);

  console.log(`Sending to ${recipientPhone}...`);
  const space = await iMsg.space({ phone: recipientPhone });
  await spectrum.send(space, text(
    "Hi! This is Alibi — your AI safety companion. " +
    "Text me when you're heading somewhere and I'll keep you safe. " +
    "Try: 'heading out, check me at 10pm'"
  ));

  console.log('Sent! The recipient can now reply and your Spectrum listener will receive it.');
  await spectrum.stop();
}

sendFirst().catch(console.error);
