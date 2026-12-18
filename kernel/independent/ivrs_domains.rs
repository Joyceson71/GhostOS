//! Read-only domain assignment check for the sibling ivrs-plan inspector.
use std::{
    collections::BTreeMap,
    env,
    process::{Command, ExitCode},
};

fn check(report: &str, requests: &[(String, u16)]) -> Result<String, String> {
    let mut bindings = BTreeMap::new();
    let mut rows = report.lines().filter(|s| s.contains(" controller="));
    for (endpoint, domain) in requests {
        let row = rows.next().ok_or("missing route")?;
        let fields: Vec<_> = row.split_whitespace().collect();
        if fields.len() != 4 || fields[0] != endpoint || *domain == 0 {
            return Err(format!("invalid assignment for {endpoint}"));
        }
        let segment = endpoint.split_once(':').ok_or("missing segment")?.0;
        let parse = |field: &str, prefix: &str| {
            field
                .strip_prefix(prefix)
                .and_then(|s| u16::from_str_radix(s, 16).ok())
                .ok_or("invalid route")
        };
        let unit = parse(fields[1], "controller=")?;
        let sid = parse(fields[2], "effective=")?;
        let key = (segment, unit, sid);
        if let Some(old) = bindings.insert(key, *domain) {
            if old != *domain {
                return Err(format!(
                    "conflicting domains {old} and {domain} for {segment}:{sid:04x} on {unit:04x}"
                ));
            }
        }
    }
    if rows.next().is_some() || bindings.is_empty() {
        return Err("unexpected route count".into());
    }
    Ok(bindings
        .into_iter()
        .map(|((seg, unit, sid), did)| {
            format!("segment={seg} controller={unit:04x} effective={sid:04x} domain={did}\n")
        })
        .collect())
}

fn run() -> Result<String, String> {
    let mut args = env::args().skip(1);
    let usage =
        "Usage: ivrs-domains TABLE ssss:rrrr=decimal_domain ... (hex segment and requester)";
    let mut cmd = Command::new(
        env::current_exe()
            .map_err(|e| e.to_string())?
            .with_file_name("ivrs-plan"),
    );
    cmd.arg(args.next().ok_or(usage)?);
    let mut requests = Vec::new();
    for arg in args {
        let (endpoint, domain) = arg.split_once('=').ok_or(usage)?;
        let (s, r) = endpoint.split_once(':').ok_or(usage)?;
        let hex = |x: &str| u16::from_str_radix(x, 16).map_err(|_| usage);
        let (seg, sid) = (hex(s)?, hex(r)?);
        cmd.arg(format!("0x{seg:x}:0x{sid:x}"));
        requests.push((
            format!("{seg:04x}:{sid:04x}"),
            domain.parse().map_err(|_| usage)?,
        ));
    }
    if requests.is_empty() {
        return Err(usage.into());
    }
    let out = cmd.output().map_err(|e| e.to_string())?;
    if !out.status.success() {
        return Err(String::from_utf8_lossy(&out.stderr).into_owned());
    }
    check(
        std::str::from_utf8(&out.stdout).map_err(|_| "invalid inspector output")?,
        &requests,
    )
}
fn main() -> ExitCode {
    match run() {
        Ok(plan) => {
            print!("{plan}");
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("{e}");
            ExitCode::FAILURE
        }
    }
}
