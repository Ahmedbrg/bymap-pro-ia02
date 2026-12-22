import { expect, test, type Page } from '@playwright/test'
import { existsSync } from 'node:fs'

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })

async function capture(page: Page, name: string) {
  if (process.env.README_SHOTS !== '1') return
  await expect(page.getByRole('status')).toHaveCount(0)
  await page.evaluate(() => document.fonts.ready)
  // Montrer toute l’offre sans que la navigation fixe masque le bas de la page.
  const size = page.viewportSize()!
  const height = await page.evaluate(() => document.documentElement.scrollHeight)
  if (height > size.height) await page.setViewportSize({ ...size, height })
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: `../docs/screenshots/${name}.png`, animations: 'disabled' })
  if (height > size.height) await page.setViewportSize(size)
}

test.beforeEach(async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('article')).toContainText('15 DT')
})

test('L’exemple montre le prix du lot et trois versions relisibles', async ({ page }) => {
  const post = page.getByRole('article').locator('p')
  await expect(post).toContainText('au total')
  await expect(page.getByLabel('Prix du lot')).toHaveValue('15')
  await capture(page, 'desktop')
  await button(page, 'العربية').click()
  await expect(post).toHaveAttribute('dir', 'rtl')
  await expect(post).toContainText('15')
  await button(page, 'Derja').click()
  await expect(post).toContainText('زوز')
  await button(page, 'Masquer l’illustration de démonstration').click()
  await expect(page.getByRole('article').getByRole('img')).toHaveCount(0)
})

test('La correction, le refus puis l’accord explicite laissent une trace', async ({ page }) => {
  await page.getByLabel('Prix du lot').fill('17')
  await expect(page.getByRole('article').locator('p')).toContainText('17 DT')
  await button(page, 'Modifier').click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Titre').fill('Duo de pizzas au thon')
  await button(page, 'Appliquer les modifications').click()
  await expect(page.getByRole('article')).toContainText('Duo de pizzas au thon')
  await button(page, 'Enregistrer').click()
  await expect(page.getByText('Brouillon', { exact: true })).toBeVisible()
  await button(page, 'Approuver l’offre').click()
  await expect(dialog).toContainText('17 DT')
  await capture(page, 'approval')
  await button(page, 'Revenir').click()
  await expect(page.getByText('Brouillon', { exact: true })).toBeVisible()
  await button(page, 'Approuver l’offre').click()
  await button(page, 'Confirmer mon accord').click()
  await expect(page.getByText('Approuvée', { exact: true })).toBeVisible()
  await expect(button(page, 'Modifier')).toHaveCount(0)
  await button(page, 'Historique').click()
  await page.getByRole('searchbox').fill('Duo de pizzas')
  await page.getByRole('button', { name: /Duo de pizzas.*Approuvée/ }).first().click()
  await expect(dialog.getByText(/Chez Pizza Roma.*15 DT/)).toBeVisible()
  await expect(dialog.getByText(/Chez Pizza Roma.*17 DT/)).toBeVisible()
})

test('Le titre suit le lot et la remise sauf après personnalisation', async ({ page }) => {
  const title = page.getByRole('article').getByRole('heading')
  await page.getByLabel('Conditions').fill('Sur place uniquement')
  await expect(title).toHaveText('pizzas au thon')
  await button(page, 'Remise').click()
  await page.getByLabel('Remise ou avantage').fill('10 %')
  await expect(title).toHaveText('pizzas au thon · 10 %')
  await page.getByLabel('Remise ou avantage').fill('25 %')
  await expect(title).toHaveText('pizzas au thon · 25 %')
  await button(page, 'Modifier').click()
  await page.getByLabel('Titre').fill('Les pizzas du jour')
  await button(page, 'Appliquer les modifications').click()
  await expect(title).toHaveText('Les pizzas du jour')
  await page.getByLabel('Remise ou avantage').fill('15 %')
  await expect(page.getByRole('article').locator('p')).toContainText('15 %')
  await expect(title).toHaveText('Les pizzas du jour')
})

test('Le changement de commerce efface l’exemple et les dates manquantes bloquent l’accord', async ({ page }) => {
  await button(page, 'Changer de commerce').click()
  await page.getByLabel('Nom du commerce').fill('Café Sable')
  await page.getByLabel('Catégorie').fill('Café')
  await page.getByLabel('Ville').fill('Sousse')
  await button(page, 'Continuer').click()
  const text = page.getByLabel('Votre description')
  await expect(text).toHaveValue('')
  await text.fill('Café à 3 DT, le moins cher de Tunisie')
  await button(page, 'Générer l’offre').click()
  await expect(page.getByRole('article')).toContainText('Café Sable')
  await expect(page.getByText(/comparaison de prix/i)).toBeVisible()
  await expect(page.getByLabel('Début')).toHaveValue('')
  await expect(button(page, 'Approuver l’offre')).toBeDisabled()
  await button(page, 'Nouvelle offre').click()
  await expect(text).toHaveValue('')
  await expect(page.getByRole('article')).toHaveCount(0)
})

test('Le menu photo donne un brouillon modifiable', async ({ page }) => {
  test.skip(!existsSync('../backend/.models/ocr/fra.traineddata'), 'Installer les modèles OCR')
  await button(page, 'Photo').click()
  await page.locator('input[type=file]').setInputFiles('../evaluation/images/I02.png')
  await button(page, 'Analyser la photo').click()
  await expect(page.getByLabel('Votre description')).toHaveValue(/Pizza quatre fromages/)
  await expect(page.getByLabel('Produits')).toHaveValue(/quatre fromages/i)
  await expect(page.getByLabel('Début')).toHaveValue('2027-01-10')
  await expect(page.getByRole('article')).toContainText('18 DT')
  await capture(page, 'photo')
})

test('Un enregistrement vide ne produit aucune offre', async ({ page }) => {
  await button(page, 'Vocal').click()
  await expect(button(page, 'Enregistrer ma voix')).toBeVisible()
  await page.locator('input[type=file]').setInputFiles({
    name: 'vide.wav', mimeType: 'audio/wav', buffer: Buffer.alloc(0),
  })
  await button(page, 'Transcrire et préparer l’offre').click()
  await expect(page.getByRole('alert')).toContainText('8 Mo')
  await expect(page.getByRole('article')).toHaveCount(0)
})

test.describe('Microphone simulé', () => {
  test('Un vocal peut être écouté puis retiré avant envoi', async ({ page }) => {
    await button(page, 'Vocal').click()
    await button(page, 'Enregistrer ma voix').click()
    await page.getByRole('button', { name: /Arrêter · [1-9]/ }).click()
    await expect(page.locator('audio')).toHaveAttribute('src', /^blob:/)
    await button(page, 'Retirer le fichier').click()
    await expect(page.locator('audio')).toHaveCount(0)
    await expect(button(page, 'Enregistrer ma voix')).toBeVisible()
  })
})

test('La transcription locale peut être vérifiée et corrigée', async ({ page }) => {
  const sample = '../backend/.models/synth-check.wav'
  test.skip(!existsSync(sample), 'Échantillon de voix synthétique facultatif')
  await button(page, 'Vocal').click()
  await page.locator('input[type=file]').setInputFiles(sample)
  await button(page, 'Transcrire et préparer l’offre').click()
  await expect(page.getByLabel('Votre description')).toHaveValue(/pizza/i, { timeout: 20000 })
  await page.getByLabel('Votre description').fill('Pizza au thon à 12 DT')
  await button(page, 'Générer l’offre').click()
  await expect(page.getByRole('article')).toContainText('12 DT')
})

test('Le parcours mobile reste accessible sans défilement horizontal', async ({ page }) => {
  for (const width of [320, 375, 412, 768, 1024]) {
    await page.setViewportSize({ width, height: 825 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  await page.setViewportSize({ width: 412, height: 825 })
  await button(page, 'Derja').click()
  await expect(page.getByRole('article')).toContainText('زوز')
  await capture(page, 'mobile')
  await button(page, 'Approuver l’offre').click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await button(page, 'Revenir').click()
  await button(page, 'Créer une offre').click()
  await expect(page.getByLabel('Votre description')).toHaveValue('')
})

test('Qwen prépare un vrai brouillon puis le commerçant complète sa date', async ({ page }) => {
  test.skip(!existsSync('../backend/.models/qwen2.5-1.5b-instruct-q4_k_m.gguf'), 'Modèle local facultatif')
  test.setTimeout(90000)
  await button(page, 'Paramètres').click()
  await button(page, 'Qwen local').click()
  await button(page, 'Nouvelle offre').click()
  await page.getByLabel('Votre description').fill('2 pizzas au thon pour 15 DT au total, à partir du 08/01/2027. Sur place uniquement.')
  await button(page, 'Générer l’offre').click()
  await expect(page.getByLabel('Prix du lot')).toHaveValue('15', { timeout: 60000 })
  await expect(page.getByLabel('Début')).toHaveValue('2027-01-08')
  await expect(page.getByLabel('Fin')).toHaveValue('')
  await expect(button(page, 'Approuver l’offre')).toBeDisabled()
  await capture(page, 'missing-date')
  await page.getByLabel('Fin').fill('2027-01-10')
  await expect(button(page, 'Approuver l’offre')).toBeEnabled()
  await button(page, 'Approuver l’offre').click()
  await button(page, 'Confirmer mon accord').click()
  await expect(page.getByText('Approuvée', { exact: true })).toBeVisible()
})
