import { Component } from "react";

/** Keeps one broken panel from blanking the whole page. */
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  render() {
    if (!this.state.hasError) return this.props.children;
    return (
      <div className="error-boundary" role="alert">
        <p>{this.props.message || "Something broke while showing this part of the page."}</p>
        <button className="secondary-btn" onClick={() => this.setState({ hasError: false })}>
          Try again
        </button>
      </div>
    );
  }
}
