import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
export default defineConfig({root,plugins:[react()],resolve:{alias:{'@':path.join(root,'src'),'@clerk/react':path.join(root,'tests/browser/clerk.jsx')}},server:{host:'127.0.0.1',port:58111,strictPort:true}});
