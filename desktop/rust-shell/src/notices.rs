//! Bounded Dunst history parser. Treat remote text as plain text, never markup.
use super::*;
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Notice {
    pub id: u32,
    pub app: String,
    pub summary: String,
}
fn clean(value: Option<String>, limit: usize, fallback: &str) -> String {
    let text = value
        .unwrap_or_default()
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ");
    if text.is_empty() {
        fallback.into()
    } else {
        text.chars().take(limit).collect()
    }
}
pub fn parse(text: &str) -> Option<Vec<Notice>> {
    if text.len() > 2 * 1024 * 1024 {
        return None;
    }
    let json = Json::parse(text)?;
    let data = member(json.root(), "data");
    if data.is_null() || unsafe { json_node_get_node_type(data) } != 1 {
        return None;
    }
    let mut result = Vec::new();
    let mut seen = std::collections::HashSet::new();
    for group in rows(data).into_iter().take(100) {
        for item in rows(group).into_iter().take(100) {
            let id = number(member(item, "id"), "data").and_then(|n| u32::try_from(n).ok());
            let Some(id) = id.filter(|n| (1..=i32::MAX as u32).contains(n)) else {
                continue;
            };
            if !seen.insert(id) {
                continue;
            }
            result.push(Notice {
                id,
                app: clean(string(member(item, "appname"), "data"), 40, "Application"),
                summary: clean(string(member(item, "summary"), "data"), 120, "Notification"),
            });
            if result.len() == 12 {
                return Some(result);
            }
        }
    }
    Some(result)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn history() {
        let fixture = r#"{"data":[[{"id":{"data":7},"appname":{"data":" App "},"summary":{"data":"<hello>\nworld"}},{"id":{"data":7}},{"id":{"data":-1}},{"id":{"data":2147483648}},{"id":{"data":"3"}}]]}"#;
        assert_eq!(
            parse(fixture),
            Some(vec![Notice {
                id: 7,
                app: "App".into(),
                summary: "<hello> world".into()
            }])
        );
        assert_eq!(parse(r#"{"data":[]}"#), Some(vec![]));
        assert!(parse("{}").is_none());
        assert!(parse("bad").is_none());
    }
}
