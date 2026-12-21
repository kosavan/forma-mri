import {build} from 'esbuild';
import {createRequire} from 'node:module';
import {dirname,join} from 'node:path';
import {existsSync, readFileSync, writeFileSync} from 'node:fs';

const require = createRequire(import.meta.url);
const root = 'skills/forma-mri';
await build({
  entryPoints: [root+'/viewer/app.js'],
  outfile: root+'/assets/viewer.js',
  bundle:true, minify:true, format:'iife', target:'es2022', legalComments:'inline',
});

const licenses = ['three','lucide'].map(name=>{
  let dir=dirname(require.resolve(name));
  while (!existsSync(join(dir,'LICENSE'))) {
    if (dir===dirname(dir)) throw Error('License missing for '+name);
    dir=dirname(dir);
  }
  return name+'\n'+readFileSync(join(dir,'LICENSE'),'utf8');
});
writeFileSync(root+'/assets/third-party.txt',licenses.join('\n\n'));
