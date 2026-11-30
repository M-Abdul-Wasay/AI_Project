
console.log("MOODLE DOWNLOADER BACKGROUND LOADED");


function cleanName(value) {
  return String(value || "Untitled")
    .normalize("NFKC")
    .replace(/[<>:"/\\|?*\x00-\x1F]/g, "_")
    .replace(/[. ]+$/g, "")
    .replace(/\.\./g, "_")
    .trim()
    .slice(0, 120) || "Untitled";
}

chrome.runtime.onMessage.addListener(
  (message, sender, sendResponse) => {

    if (message.action !== "DOWNLOAD_FILES") return;

    (async () => {
      const results = [];

      // Find files that Chrome already knows exist.
      const existingDownloads = await chrome.downloads.search({
        exists: true
      });

      const normalizePath = path =>
        String(path).replace(/\\/g, "/").toLowerCase();

      const existingPaths = new Set(
        existingDownloads.map(item =>
          normalizePath(item.filename)
        )
      );

      for (const file of message.files || []) {
        try {
          const courseFolder = file.courseId
            ? `${file.course} [${file.courseId}]`
            : file.course;

          const filename = [
            "NUST Moodle",
            cleanName(courseFolder),
            cleanName(file.section),
            cleanName(file.name)
          ].join("/");
          const normalizedTarget =
            normalizePath(filename);

          // Skip if this exact file already exists.
          const alreadyExists = [...existingPaths].some(
            path => path.endsWith("/" + normalizedTarget)
          );

          if (alreadyExists) {
            results.push({
              name: file.name,
              success: false,
              skipped: true
            });

            continue;
          }

          const downloadId = await chrome.downloads.download({
            url: file.url,
            filename: filename,
            conflictAction: "uniquify",
            saveAs: false
          });

          results.push({
            name: file.name,
            success: true,
            downloadId: downloadId
          });

          // Prevent duplicates within the same batch.
          existingPaths.add(
            normalizePath(filename)
          );

        } catch (error) {
          console.error("DOWNLOAD ERROR:", error);

          results.push({
            name: file.name,
            success: false,
            error: error.message
          });
        }
      }

      sendResponse({
        started: results.filter(r => r.success).length,
        failed: results.filter(r =>
          !r.success && !r.skipped
        ).length,
        skipped: results.filter(r => r.skipped).length,
        results: results
      });

    })();

    return true;
  }
);

