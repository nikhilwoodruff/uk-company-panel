import {fileURLToPath} from 'node:url'
export default {
  turbopack: {root: fileURLToPath(new URL('..', import.meta.url))},
  async rewrites() {
    return [{source:'/api/:path*',destination:'http://127.0.0.1:8087/api/:path*'}]
  }
}
