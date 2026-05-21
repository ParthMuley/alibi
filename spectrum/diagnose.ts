import * as dotenv from 'dotenv';
import { cloud } from 'spectrum-ts';

dotenv.config({ path: '../.env' });

const PROJECT_ID = process.env.PHOTON_PROJECT_ID ?? '';
const PROJECT_SECRET = process.env.PHOTON_PROJECT_SECRET ?? '';

async function diagnose() {
  console.log('Project ID:', PROJECT_ID);
  console.log('');

  // Get iMessage token + assigned number (requires both projectId + projectSecret)
  console.log('--- Enable iMessage platform ---');
  const platforms = await cloud.togglePlatform(PROJECT_ID, PROJECT_SECRET, 'imessage', true);
  console.log(JSON.stringify(platforms, null, 2));
  console.log('');

  console.log('--- iMessage Tokens ---');
  const imessageTokens = await cloud.issueImessageTokens(PROJECT_ID, PROJECT_SECRET);
  console.log(JSON.stringify(imessageTokens, null, 2));
}

diagnose().catch(console.error);
