use std::{
    path::{Path, PathBuf},
    process::Command,
    time::{SystemTime, UNIX_EPOCH},
};

use image::{imageops, RgbaImage};

use crate::desktop::Rect;

pub fn wayland_host() -> bool {
    let session = std::env::var("XDG_SESSION_TYPE").unwrap_or_default();
    if session.eq_ignore_ascii_case("wayland") {
        return true;
    }
    !std::env::var("WAYLAND_DISPLAY")
        .unwrap_or_default()
        .is_empty()
}

pub fn is_blank(frame: &RgbaImage) -> bool {
    let pixels: Vec<_> = frame
        .pixels()
        .step_by((frame.len() / 20_000).max(1))
        .collect();
    if pixels.is_empty() {
        return true;
    }
    let mut uniq = std::collections::HashSet::new();
    let mut lum_sum = 0.0f64;
    for p in &pixels {
        uniq.insert((p[0] / 8, p[1] / 8, p[2] / 8));
        lum_sum += 0.2126 * f64::from(p[0]) + 0.7152 * f64::from(p[1]) + 0.0722 * f64::from(p[2]);
    }
    let lum = lum_sum / pixels.len() as f64;
    lum < 4.0 || uniq.len() <= 3
}

pub fn capture_rect(b: Rect) -> Result<RgbaImage, Box<dyn std::error::Error + Send + Sync>> {
    let stamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let dir = std::env::temp_dir().join(format!(
        "deskdive-capture-{}-{stamp}",
        std::process::id()
    ));
    std::fs::create_dir_all(&dir)?;
    let result = capture_rect_in(&dir, b);
    let _ = std::fs::remove_dir_all(&dir);
    result
}

fn capture_rect_in(
    dir: &Path,
    b: Rect,
) -> Result<RgbaImage, Box<dyn std::error::Error + Send + Sync>> {
    if let Some(path) = cosmic_screenshot(dir)? {
        return crop_loaded(&path, b);
    }
    let grim_path = dir.join("grim.png");
    if Command::new("grim")
        .args(["-t", "png"])
        .arg(&grim_path)
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
        && grim_path.is_file()
    {
        return crop_loaded(&grim_path, b);
    }
    Err("cosmic-screenshot and grim capture failed".into())
}

fn cosmic_screenshot(dir: &Path) -> Result<Option<PathBuf>, Box<dyn std::error::Error + Send + Sync>> {
    let out = Command::new("cosmic-screenshot")
        .args([
            "--interactive=false",
            "--modal=false",
            "--notify=false",
            "--save-dir",
        ])
        .arg(dir)
        .output()?;
    if !out.status.success() {
        return Ok(None);
    }
    let stdout = String::from_utf8_lossy(&out.stdout).trim().to_string();
    if !stdout.is_empty() && Path::new(&stdout).is_file() {
        return Ok(Some(PathBuf::from(stdout)));
    }
    let mut newest: Option<(std::time::SystemTime, PathBuf)> = None;
    for entry in std::fs::read_dir(dir)? {
        let entry = entry?;
        let path = entry.path();
        if path
            .extension()
            .is_some_and(|e| e == "png" || e == "jpg" || e == "jpeg")
        {
            let modified = entry.metadata()?.modified()?;
            if newest.as_ref().is_none_or(|(t, _)| modified > *t) {
                newest = Some((modified, path));
            }
        }
    }
    Ok(newest.map(|(_, p)| p))
}

fn crop_loaded(path: &Path, b: Rect) -> Result<RgbaImage, Box<dyn std::error::Error + Send + Sync>> {
    let img = image::open(path)?.to_rgba8();
    let (w, h) = (img.width(), img.height());
    if b.x <= 0 && b.y <= 0 && b.width >= w && b.height >= h {
        return Ok(img);
    }
    let x = b.x.clamp(0, w.saturating_sub(1) as i32) as u32;
    let y = b.y.clamp(0, h.saturating_sub(1) as i32) as u32;
    let width = (b.width as u32).min(img.width().saturating_sub(x));
    let height = (b.height as u32).min(img.height().saturating_sub(y));
    Ok(imageops::crop_imm(&img, x, y, width, height).to_image())
}

#[cfg(test)]
mod tests {
    use super::*;
    use image::Rgba;

    #[test]
    fn blank_frame_detected_from_low_luma_sample() {
        let frame = RgbaImage::from_pixel(100, 100, Rgba([0, 0, 0, 255]));
        assert!(is_blank(&frame));
    }

    #[test]
    fn non_blank_frame_has_spread_and_luma() {
        let frame = RgbaImage::from_fn(200, 200, |x, y| {
            if x < 100 {
                Rgba([220, 200, 30, 255])
            } else {
                Rgba([y as u8, 40, 200, 255])
            }
        });
        assert!(!is_blank(&frame));
    }
}