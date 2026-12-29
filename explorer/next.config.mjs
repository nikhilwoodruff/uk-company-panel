const pages = process.env.NEXT_PUBLIC_PAGES === 'true'
export default pages ? {
  output: 'export',
  basePath: '/uk-company-panel',
} : {
  async rewrites() {
    return [{source:'/api/:path*',destination:'http://127.0.0.1:8087/api/:path*'}]
  }
}
