# AWS Hosting Quick-Guide (Fog Mode)

## Backend (Zero-Docker AWS SAM — `ap-south-1` Mumbai)

```powershell
# 1. Verify AWS identity (never paste keys into chat or git)
aws sts get-caller-identity

# 2. Validate & build pure-Python Lambdas (no Docker needed!)
sam validate --template infra/template.yaml
sam build --template infra/template.yaml --use-container false

# 3. Deploy stack (replace email with your inbox for SNS confirmation)
sam deploy --guided `
  --stack-name fog-mode `
  --region ap-south-1 `
  --capabilities CAPABILITY_IAM `
  --parameter-overrides "AlertEmail=YOUR_EMAIL@EXAMPLE.COM AllowedOrigins=* Environment=prod AllowPublicSubscribe=true"
```

After deploy, open your email inbox (check Spam/Promotions) and click **Confirm subscription** on the AWS Notification email.

---

## Frontend Hosting — Choose Either Option

### Option A: AWS Amplify Hosting (Fastest — ~3 minutes)
1. Push `fog-mode/` to a public GitHub repo.
2. Open AWS Console → **AWS Amplify** → **Create new app** → connect GitHub repo.
3. Set **App root / Base directory:** `frontend` (auto-detects Vite).
4. Add Environment Variable: `VITE_API_BASE_URL` = `<ApiUrl from CloudFormation Outputs>` (no trailing slash).
5. Build command: `npm run build` · Output directory: `dist`.
6. Deploy! Amplify automatically gives you a public `https://*.amplifyapp.com` URL with SPA routing.

### Option B: Private S3 + CloudFront OAC (Recommended for full AWS polish)
1. Create a private S3 bucket (Block all public access **ON**), e.g. `fog-mode-web-<account-id>`.
2. Create a CloudFront distribution pointing to the S3 bucket using **Origin Access Control (OAC)** (let CloudFront auto-update the bucket policy).
3. Under **Default root object**, set `index.html`.
4. Under **Error pages**, add TWO custom error responses for React Router SPA refresh:
   - HTTP `403` → Response page path `/index.html`, HTTP Response code `200`.
   - HTTP `404` → Response page path `/index.html`, HTTP Response code `200`.
5. Run:
   ```powershell
   ./infra/deploy_frontend.ps1 -ApiUrl "<ApiUrl>" -BucketName "fog-mode-web-<account-id>" -DistributionId "<CF-DIST-ID>"
   ```

*(Optional hardening)*: Re-deploy the backend stack with `AllowedOrigins="https://<your-cloudfront-or-amplify-domain>"` and `FrontendUrl="https://<your-cloudfront-or-amplify-domain>"` so SNS emails include deep links straight to your live trip!
