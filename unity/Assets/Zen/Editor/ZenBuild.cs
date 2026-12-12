using System.IO;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace Zen.EditorTools
{
    /// <summary>
    /// Builds the Zen frontend into unity/Build/Zen.exe.
    /// In Unity: menu Zen > Build Windows App.
    /// From a terminal: Unity.exe -quit -projectPath unity -executeMethod Zen.EditorTools.ZenBuild.Build
    /// </summary>
    public static class ZenBuild
    {
        const string ScenePath = "Assets/Zen/Zen.unity";

        [MenuItem("Zen/Build Windows App")]
        public static void Build()
        {
            EnsureScene();
            Configure();
            string exe = Path.GetFullPath(Path.Combine(Application.dataPath, "..", "Build", "Zen.exe"));
            var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = new[] { ScenePath },
                locationPathName = exe,
                target = BuildTarget.StandaloneWindows64,
                options = BuildOptions.None,
            });
            var s = report.summary;
            Debug.Log($"[ZenBuild] {s.result}: {exe} ({s.totalSize / (1024 * 1024)} MB, {s.totalErrors} errors, {s.totalTime.TotalSeconds:0}s)");
            if (Application.isBatchMode || System.Environment.CommandLine.Contains("-executeMethod"))
                EditorApplication.Exit(s.result == BuildResult.Succeeded ? 0 : 1);
        }

        [MenuItem("Zen/Open Zen Scene")]
        public static void EnsureScene()
        {
            if (!File.Exists(ScenePath))
            {
                // an empty scene: ZenApp builds everything in code when it starts
                var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                EditorSceneManager.SaveScene(scene, ScenePath);
            }
            else if (EditorSceneManager.GetActiveScene().path != ScenePath)
            {
                EditorSceneManager.OpenScene(ScenePath);
            }
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
        }

        static void Configure()
        {
            PlayerSettings.companyName = "Warda Rehman";
            PlayerSettings.productName = "Zen";
            PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
            PlayerSettings.defaultScreenWidth = 1600;
            PlayerSettings.defaultScreenHeight = 900;
            PlayerSettings.resizableWindow = true;
            PlayerSettings.runInBackground = true;
            PlayerSettings.visibleInBackground = true;
            PlayerSettings.usePlayerLog = true;
            PlayerSettings.SplashScreen.show = false;
            PlayerSettings.SplashScreen.showUnityLogo = false;
            QualitySettings.antiAliasing = 4;
        }
    }
}
