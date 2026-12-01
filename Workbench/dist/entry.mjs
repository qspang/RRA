import config from './config.mjs';
import {bootWorkspace} from './session-ui.mjs';

await bootWorkspace(config.authRequired === true);
