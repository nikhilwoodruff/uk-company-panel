import './explorer.css'

const title = 'UK company accounts'
const description = 'Search public accounts for 4.3 million UK companies, explore 39 financial measures over time and download the full dataset.'
const url = 'https://nikhilwoodruff.github.io/uk-company-panel/'
const images = [{
  url: url + 'uk-company-accounts.png?v=2',
  width: 1200, height: 630,
  alt: 'UK company accounts. Net assets for 12 companies from 2016 to 2025, each on its own scale.'
}]

export const metadata = {
  title, description,
  openGraph: {type: 'website', url, title, description, images},
  twitter: {card: 'summary_large_image', title, description, images},
  // Prevent browsers from inheriting the host's favicon.
  icons: {icon: 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAAEklEQVR4nGNgGAWjYBSMAggAAAQQAAFVN1rQAAAAAElFTkSuQmCC'},
  alternates: {types: {'application/zip': 'https://github.com/nikhilwoodruff/uk-company-panel/releases/download/v1.0/uk-company-panel-v1.0.zip'}}
}
export default function Layout({children}) {
  return <html lang="en-GB"><body>{children}</body></html>
}
