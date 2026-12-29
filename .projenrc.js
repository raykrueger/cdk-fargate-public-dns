const { awscdk } = require('projen');
const { NpmAccess } = require('projen/lib/javascript');
const project = new awscdk.AwsCdkConstructLibrary({
  author: 'Ray Krueger',
  authorAddress: 'raykrueger@gmail.com',
  cdkVersion: '2.280.0',
  constructsVersion: '10.8.1',
  defaultReleaseBranch: 'main',
  name: '@raykrueger/cdk-fargate-public-dns',
  repositoryUrl: 'https://github.com/raykrueger/cdk-fargate-public-dns.git',
  description: 'An AWS CDK module that listens for ECS Tasks to enter RUNNING state and then updates a Route 53 hosted zone with the public IP address attached to the task.',
  releaseToNpm: true,
  npmAccess: NpmAccess.PUBLIC,
  npmTrustedPublishing: true,
  githubOptions: {
    mergify: false,
  },
  buildWorkflowOptions: {
    preBuildSteps: [{
      name: 'Test the DNS Lambda',
      run: [
        'python3 -m venv "$RUNNER_TEMP/lambda-tests"',
        'source "$RUNNER_TEMP/lambda-tests/bin/activate"',
        'python3 -m pip install -r test/requirements.txt',
        'npx projen test:lambda',
      ].join('\n'),
    }],
  },
  minNodeVersion: '24.0.0',
  // Node 24.0.0 bundles npm 11.0.0, but OIDC trusted publishing requires
  // npm 11.5.1+. Use '24.x' in workflows to get the latest Node 24 patch.
  workflowNodeVersion: '24.x',
  catalog: {
    announce: false,
    twitter: 'raykrueger',
  },
  // deps: [],                /* Runtime dependencies of this module. */
  // description: undefined,  /* The description is just a string that helps people understand the purpose of the package. */
  devDeps: [
    '@types/prettier@2.7.3',
  ], /* Build dependencies for this module. */
  // packageName: undefined,  /* The "name" in package.json. */
});
project.addTask('test:lambda', {
  description: 'Run the Lambda unit and Boto3 Stubber tests without AWS credentials',
  exec: 'python3 -B -m unittest discover -s test -v',
});
project.synth();
