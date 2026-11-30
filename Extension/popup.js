
const scanBtn = document.getElementById("scanBtn");
const downloadBtn = document.getElementById("downloadBtn");
const status = document.getElementById("status");
const courseList = document.getElementById("courseList");

let scannedResources = [];

scanBtn.addEventListener("click", async () => {
  downloadBtn.disabled = true;
  status.textContent = "Scanning LMS course...";
  scanBtn.disabled = true;
  courseList.replaceChildren();

  try {
    const [tab] = await chrome.tabs.query({
      active: true,
      currentWindow: true
    });

    if (!tab?.id || !tab.url?.startsWith(
      "https://lms.nust.edu.pk/"
    )) {
      status.textContent =
        "Please open a NUST LMS course first.";
      return;
    }

    const response = await chrome.tabs.sendMessage(
      tab.id,
      { action: "SCAN_COURSES" }
    );
    scannedResources = response.resources || [];

    // Enable button when resources are found
    if (scannedResources.length > 0) {
      downloadBtn.disabled = false;
      downloadBtn.removeAttribute("disabled");
    } else {
      downloadBtn.disabled = true;
    }

    console.log("Resources found:", scannedResources.length);
    console.log("Download button disabled:", downloadBtn.disabled);

    const heading = document.createElement("h3");
    heading.textContent =
      `Found ${scannedResources.length} resources across ${response.courses.length} courses`;
    courseList.appendChild(heading);

    if (scannedResources.length === 0) {
      status.textContent = "No resource links found.";
      return;
    }

    scannedResources.forEach(resource => {
      const item = document.createElement("div");
      item.style.marginBottom = "10px";

      const section = document.createElement("strong");
      section.textContent = resource.section;

      const name = document.createElement("p");
      name.textContent = resource.name;

      item.append(section, name);
      courseList.appendChild(item);
    });

    status.textContent =
      `Found ${scannedResources.length} resources!`;

  } catch (error) {
    console.error("LMS scan error:", error);

    status.textContent =
      "Couldn't scan this page. Refresh your LMS course and try again.";
  } finally {
    scanBtn.disabled = false;
  }
});

downloadBtn.addEventListener("click", async () => {
  if (scannedResources.length === 0) {
    status.textContent = "Scan a course first.";
    return;
  }

  downloadBtn.disabled = true;

  try {
    const [tab] = await chrome.tabs.query({
      active: true,
      currentWindow: true
    });

    const filesToDownload = [];
    const failedFiles = [];

    // Resolve every LMS resource first.
    for (let i = 0; i < scannedResources.length; i++) {
      const file = scannedResources[i];

      status.textContent =
        `Resolving ${i + 1}/${scannedResources.length}: ${file.name}`;

      try {
        const resolved = await chrome.tabs.sendMessage(
          tab.id,
          {
            action: "RESOLVE_RESOURCE",
            url: file.url
          }
        );

        if (!resolved.success) {
          throw new Error(resolved.error);
        }

        const actualName = decodeURIComponent(
          resolved.fileUrl.split("/").pop().split("?")[0]
        );

        filesToDownload.push({
          ...file,
          name: actualName,
          url: resolved.fileUrl
        });

      } catch (error) {
        console.error("Resolution failed:", file.name, error);

        failedFiles.push({
          name: file.name,
          error: error.message
        });
      }
    }

    // Send all successfully resolved files to background.js.
    if (filesToDownload.length > 0) {
      status.textContent =
        `Downloading ${filesToDownload.length} files...`;

      const result = await chrome.runtime.sendMessage({
        action: "DOWNLOAD_FILES",
        files: filesToDownload
      });

      const totalFailed =
        failedFiles.length + result.failed;

      status.textContent =
        `Downloaded: ${result.started}. Skipped: ${result.skipped}. Failed: ${totalFailed}.`;
      console.log("Download results:", result);
      console.log("Resolution failures:", failedFiles);

    } else {
      status.textContent =
        "No files could be resolved. Check the console.";
    }

  } catch (error) {
    console.error("Download error:", error);
    status.textContent = `Error: ${error.message}`;

  } finally {
    downloadBtn.disabled = false;
  }
});
