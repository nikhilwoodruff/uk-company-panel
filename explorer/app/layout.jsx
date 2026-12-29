import './explorer.css'

export const metadata = {
  title: 'UK company accounts',
  // Prevent browsers from inheriting the host's favicon.
  icons: {icon: 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAAEklEQVR4nGNgGAWjYBSMAggAAAQQAAFVN1rQAAAAAElFTkSuQmCC'},
  alternates: {types: {'application/zip': 'https://github.com/nikhilwoodruff/uk-company-panel/releases/download/v1.0/uk-company-panel-v1.0.zip'}}
}
export default function Layout({children}) {
  return <html lang="en-GB"><body>{children}</body></html>
}
