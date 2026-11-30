using System.Runtime.Versioning;

// Direct Framework csc builds do not emit the project TargetFramework property.
// Share the real target across launcher, worker, publisher and offline probes so
// framework networking uses OS defaults rather than legacy SSL3/TLS1.0 switches.
[assembly: TargetFramework(".NETFramework,Version=v4.8", FrameworkDisplayName = ".NET Framework 4.8")]
