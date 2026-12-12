using UnityEngine;

namespace Zen
{
    /// <summary>
    /// Bloom, edge fringe and the state-change glitch, applied to the camera's picture.
    /// The HUD is drawn by this camera too, so its bright lines glow as well.
    /// </summary>
    [RequireComponent(typeof(Camera))]
    public class ZenPost : MonoBehaviour
    {
        public float Threshold = 0.72f;
        public float Knee = 0.55f;
        public float Intensity = 0.95f;
        public float Fringe = 0.0035f;
        [Range(1, 8)] public int Iterations = 6;

        float glitch;
        Material material;
        readonly RenderTexture[] levels = new RenderTexture[8];

        static readonly int FilterId = Shader.PropertyToID("_Filter");
        static readonly int IntensityId = Shader.PropertyToID("_Intensity");
        static readonly int FringeId = Shader.PropertyToID("_Fringe");
        static readonly int GlitchId = Shader.PropertyToID("_Glitch");
        static readonly int SourceId = Shader.PropertyToID("_SourceTex");

        /// <summary>A short burst of digital glitch (0..1).</summary>
        public void Glitch(float amount = 1f) => glitch = Mathf.Max(glitch, amount);

        void Update() => glitch = Mathf.Max(0, glitch - Time.unscaledDeltaTime * 3.5f);

        void OnRenderImage(RenderTexture source, RenderTexture destination)
        {
            if (material == null)
            {
                var shader = Resources.Load<Shader>("ZenBloom");
                if (shader == null || !shader.isSupported)
                {
                    Graphics.Blit(source, destination);
                    enabled = false;
                    return;
                }
                material = new Material(shader) { hideFlags = HideFlags.HideAndDontSave };
            }

            float knee = Threshold * Knee + 0.00001f;
            material.SetVector(FilterId, new Vector4(Threshold, Threshold - knee, 2 * knee, 0.25f / knee));
            material.SetFloat(IntensityId, Intensity);
            material.SetFloat(FringeId, Fringe);
            material.SetFloat(GlitchId, glitch);

            int width = source.width / 2, height = source.height / 2;
            var format = source.format;
            var current = levels[0] = RenderTexture.GetTemporary(width, height, 0, format);
            Graphics.Blit(source, current, material, 0);
            int count = 1;
            for (; count < Iterations; count++)
            {
                width /= 2;
                height /= 2;
                if (height < 2) break;
                levels[count] = RenderTexture.GetTemporary(width, height, 0, format);
                Graphics.Blit(current, levels[count], material, 1);
                current = levels[count];
            }
            for (int i = count - 2; i >= 0; i--)
            {
                Graphics.Blit(current, levels[i], material, 2);
                current = levels[i];
            }
            material.SetTexture(SourceId, source);
            Graphics.Blit(current, destination, material, 3);
            for (int i = 0; i < count; i++)
            {
                RenderTexture.ReleaseTemporary(levels[i]);
                levels[i] = null;
            }
        }

        void OnDestroy()
        {
            if (material != null) Destroy(material);
        }
    }
}
