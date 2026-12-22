document.addEventListener('DOMContentLoaded', async function () {
  const nameEl = document.getElementById('mbAccountName');
  const avatarEl = document.getElementById('mbAvatar');
  const btn = document.getElementById('mbAccountBtn');
  const menu = document.getElementById('mbAccountMenu');

let patient;

try {
    patient = await PatientAuth.requireUser();
    if (!patient) return;

} catch (error) {
    console.error('Lỗi xác thực:', error);

    if (nameEl) nameEl.textContent = 'Chưa xác thực';
    if (avatarEl) avatarEl.textContent = '?';
    if (btn) btn.disabled = true;

    return;
}

  const name = String(
    patient.fullname ||
    patient.full_name ||
    patient.fullName ||
    patient.ho_ten ||
    patient.hoTen ||
    patient.name ||
    'Bệnh nhân'
  ).trim();

  // Hiển thị tên bệnh nhân
  if (nameEl) {
    nameEl.textContent = name;
  }

  // Tạo avatar bằng chữ viết tắt
  const parts = name.split(/\s+/);

  if (avatarEl) {
    avatarEl.textContent =
      name === 'Bệnh nhân'
        ? 'BN'
        : (
            (parts[0][0] || '') +
            (
              parts.length > 1
                ? parts[parts.length - 1][0]
                : ''
            )
          ).toUpperCase();
  }

  // Mở / đóng menu tài khoản
  if (btn && menu) {
    btn.addEventListener('click', () => {
      menu.hidden = !menu.hidden;

      btn.setAttribute(
        'aria-expanded',
        String(!menu.hidden)
      );
    });

    // Đóng menu khi bấm ra ngoài
    document.addEventListener('click', e => {
      if (!e.target.closest('.mb-account')) {
        menu.hidden = true;

        btn.setAttribute(
          'aria-expanded',
          'false'
        );
      }
    });
  }

    // Đăng xuất
  const logoutBtn = document.getElementById('mbLogout');

  if (logoutBtn) {
    logoutBtn.addEventListener('click', async () => {
      if (!confirm('Bạn có chắc chắn muốn đăng xuất?')) {
        return;
      }

      logoutBtn.disabled = true;

      try {
        await PatientAuth.logout();
      } catch (error) {
        console.error(error);
        alert('Không thể đăng xuất. Vui lòng thử lại.');
      } finally {
        logoutBtn.disabled = false;
      }
    });
  }
});
