import { expect, test } from '@playwright/test'

const username = process.env.E2E_ADMIN_USERNAME
const password = process.env.E2E_ADMIN_PASSWORD

test.describe('Inkwell Novel Reader flow', () => {
  test.skip(!username || !password, 'ADMIN credentials in novel_reader/.env are required')

  test('login → library → EN/VI → read → scroll → refresh → search', async ({ page }) => {
    await page.goto('/login')
    await page.getByLabel('Tên đăng nhập').fill(username!)
    await page.getByLabel('Mật khẩu', { exact: true }).fill(password!)
    await page.getByRole('button', { name: 'Hiện mật khẩu' }).click()
    await expect(page.getByLabel('Mật khẩu', { exact: true })).toHaveAttribute('type', 'text')
    await page.screenshot({ path: 'test-results/login-password-visible.png' })
    await page.getByRole('button', { name: 'Ẩn mật khẩu' }).click()
    await page.getByRole('button', { name: 'Đăng nhập' }).click()

    await expect(page.getByRole('heading', { name: 'Thư viện' })).toBeVisible({ timeout: 180_000 })
    await expect(page.getByTestId('app-footer')).toBeVisible()
    await page.screenshot({ path: 'test-results/desktop-library.png' })
    await page.getByRole('button', { name: 'Tài khoản' }).click()
    await expect(page.getByRole('menuitem', { name: /Đăng xuất/ })).toBeVisible()
    // Popper needs a layout tick; the menu must be inside the viewport, not
    // merely "visible" in the CSS sense (a broken ref leaves it at translate(0,-200%)).
    const menuBox = await page.locator('[role="menu"]').boundingBox()
    expect(menuBox && menuBox.y > 0).toBeTruthy()
    await page.waitForTimeout(200)
    await page.screenshot({ path: 'test-results/account-menu.png' })
    await page.keyboard.press('Escape')
    const titles = page.locator('button:has-text("Mở truyện")')
    await expect(titles.first()).toBeVisible()
    expect(await titles.count()).toBeGreaterThanOrEqual(4) // text + manga titles
    expect(await page.locator('img').count()).toBe(0)

    await titles.first().click()
    await expect(page.getByRole('tab', { name: 'VI' })).toHaveAttribute('data-state', 'active')
    await page.getByRole('tab', { name: 'EN' }).click()
    await page.getByRole('tab', { name: 'VI' }).click()
    await expect(page.getByTestId('chapter-list').getByRole('img', { name: 'Chưa đọc' }).first()).toBeVisible()
    await page.screenshot({ path: 'test-results/chapter-list.png' })
    await page.getByTestId('chapter-list').getByRole('button').first().click()

    await expect(page.getByTestId('reader-view')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Chương sau', exact: true })).toBeVisible()
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight / 2))
    await expect(page.getByRole('progressbar')).toBeVisible()
    await page.screenshot({ path: 'test-results/reader-progress.png' })
    await expect(page.getByTestId('app-footer')).toBeVisible()
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
    await page.screenshot({ path: 'test-results/reader-bottom.png' })
    await page.evaluate(() => window.scrollTo(0, 600))
    await page.waitForTimeout(1500)
    await page.reload()
    await expect(page.getByTestId('reader-view')).toBeVisible()
    await page.waitForTimeout(1000)
    expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(100)

    await page.getByRole('button', { name: 'Mở tìm kiếm' }).first().click()
    const searchInput = page.getByRole('combobox', { name: 'Tìm kiếm' })
    await expect(page.locator('[cmdk-item]').first()).toBeVisible() // suggestions on open
    await searchInput.fill('wire') // partial prefix, not the full title
    await expect(page.locator('[cmdk-item]').first()).toBeVisible()
    await page.screenshot({ path: 'test-results/search-dialog.png' })
  })

  test('manga chapter: full vertical list, scroll progress and restore', async ({ page }) => {
    await page.goto('/login')
    await page.getByLabel('Tên đăng nhập').fill(username!)
    await page.getByLabel('Mật khẩu', { exact: true }).fill(password!)
    await page.getByRole('button', { name: 'Đăng nhập' }).click()
    await expect(page.getByRole('heading', { name: 'Thư viện' })).toBeVisible({ timeout: 180_000 })

    const mangaCard = page.locator('.card-hover').filter({ hasText: 'Manhwa' }).first()
    await expect(mangaCard).toBeVisible()
    await mangaCard.getByRole('button', { name: 'Mở truyện' }).click()
    // Manga corpus has both languages; the EN tab carries the chapters.
    await page.getByRole('tab', { name: 'EN' }).click()
    await page.getByTestId('chapter-list').getByRole('button').first().click()
    const counter = page.locator('.tabular', { hasText: /^\d+ \/ \d+$/ })
    await expect(counter).toBeVisible({ timeout: 30_000 })
    const total = Number((await counter.innerText()).split('/')[1].trim())
    expect(total).toBeGreaterThan(1)
    // The whole chapter is in the DOM as one lazy-loaded vertical list.
    expect(await page.locator('img[data-page]').count()).toBe(total)
    await expect(page.locator('img[data-page="1"]')).toBeVisible()
    await expect(page.locator('img[data-page="2"]')).toBeVisible()
    expect(await page.getByRole('button', { name: 'Trang sau' }).count()).toBe(0)
    await page.screenshot({ path: 'test-results/manga-reader.png' })

    // Center the second page so the IntersectionObserver band (-30%..-30%) sees it.
    await page.locator('img[data-page="2"]').evaluate((el) => el.scrollIntoView({ block: 'center' }))
    await expect(counter).toHaveText(`2 / ${total}`, { timeout: 15_000 })
    await page.reload()
    await expect(page.locator('.tabular', { hasText: /^\d+ \/ \d+$/ })).toHaveText(`2 / ${total}`, { timeout: 30_000 })
  })

  test('mobile viewport keeps the chapter list reachable', async ({ browser }) => {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } })
    const page = await context.newPage()
    await page.goto('/login')
    await expect(page.getByLabel('Tên đăng nhập')).toBeVisible()
    await page.screenshot({ path: 'test-results/mobile-login.png' })

    await page.getByLabel('Tên đăng nhập').fill(username!)
    await page.getByLabel('Mật khẩu', { exact: true }).fill(password!)
    await page.getByRole('button', { name: 'Đăng nhập' }).click()
    await expect(page.getByRole('heading', { name: 'Thư viện' })).toBeVisible({ timeout: 180_000 })
    await page.locator('button:has-text("Mở truyện")').first().click()
    await page.getByTestId('chapter-list').getByRole('button').nth(4).click()
    await page.getByRole('button', { name: 'Danh sách chương' }).click()
    const list = page.getByRole('dialog', { name: 'Danh sách chương' }).getByTestId('chapter-list')
    await expect(list).toBeVisible()
    const active = list.locator('[aria-current="location"]')
    await expect(active).toBeVisible()
    const [activeBox, listBox] = [await active.boundingBox(), await list.boundingBox()]
    expect(
      activeBox && listBox && activeBox.y >= listBox.y && activeBox.y <= listBox.y + listBox.height,
    ).toBeTruthy()
    await page.screenshot({ path: 'test-results/active-chapter.png' })
    await list.evaluate((el) => { el.scrollTop = 400; el.scrollLeft = 200 })
    await page.waitForTimeout(200)
    await page.screenshot({ path: 'test-results/chapter-list-mobile.png' })
    await context.close()
  })
})
