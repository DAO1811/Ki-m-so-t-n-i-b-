(() => {
  const button = document.getElementById("choose-drive-folder");
  if (!button) return;
  const status = document.getElementById("drive-status"),
    config = JSON.parse(document.getElementById("picker-config").textContent);
  // The cookie first: signing in again, also in another tab, renews the
  // security token, and the copy written into this page is then refused.
  const csrf = () => {
    const cookie = document.cookie
      .split(";")
      .map((c) => c.trim())
      .find((c) => c.startsWith("csrftoken="));
    const value = cookie ? decodeURIComponent(cookie.slice(10)) : "";
    return value || document.querySelector("[name=csrfmiddlewaretoken]").value;
  };
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const response = await fetch(button.dataset.tokenUrl, {
        method: "POST",
        headers: { "X-CSRFToken": csrf() },
      });
      let data;
      try {
        data = await response.json();
      } catch (error) {
        // A 403 page instead of an answer: only loading the page again helps.
        if (response.status === 403)
          throw new Error(
            "Trang đã cũ. Vui lòng tải lại trang rồi chọn lại thư mục.",
          );
        throw error;
      }
      if (!response.ok) throw new Error(data.error);
      await new Promise((resolve, reject) =>
        gapi.load("picker", {
          callback: resolve,
          onerror: () => reject(new Error("Không tải được bộ chọn Google.")),
        }),
      );
      const view = new google.picker.DocsView(google.picker.ViewId.FOLDERS)
        .setIncludeFolders(true)
        .setSelectFolderEnabled(true);
      const picker = new google.picker.PickerBuilder()
        .addView(view)
        .setOAuthToken(data.access_token)
        .setDeveloperKey(config.key)
        .setAppId(config.appId)
        .setOrigin(location.origin)
        .setTitle("Chọn đúng thư mục lưu trữ đã chỉ định")
        .setCallback((result) => {
          if (result.action === google.picker.Action.PICKED) {
            const form = document.getElementById("drive-folder-form");
            document.getElementById("drive-folder-id").value =
              result.docs[0].id;
            // This script sends the form itself: with the current token too.
            form.querySelector("[name=csrfmiddlewaretoken]").value = csrf();
            form.submit();
          }
        })
        .build();
      picker.setVisible(true);
    } catch (error) {
      status.textContent = error.message || "Không mở được Google Picker.";
    } finally {
      button.disabled = false;
    }
  });
})();
